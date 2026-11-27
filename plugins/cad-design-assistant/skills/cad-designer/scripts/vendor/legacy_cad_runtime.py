"""Explicit CAD editing and preview helpers, extracted from the verified local runtime."""

import json
import time
from pathlib import Path

import pythoncom
import win32com.client


def retry(operation):
    deadline = time.monotonic() + 12
    while True:
        try:
            return operation()
        except (pythoncom.com_error, AttributeError) as error:
            if isinstance(error, pythoncom.com_error) and error.hresult not in (-2147418111, -2147417846):
                raise
            if time.monotonic() >= deadline:
                raise
            pythoncom.PumpWaitingMessages()
            time.sleep(0.2)


def array(values):
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, values)


def objects(values):
    return win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, values)


class Drawing:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Use cad_runtime.Drawing with an owned session")

    def point(self, x, y):
        return array([self.origin[0] + x, self.origin[1] + y, 0])

    def coordinate(self, point):
        return f'{self.origin[0] + point[0]:.6f},{self.origin[1] + point[1]:.6f}'

    def model(self):
        retry(lambda: self.doc.SetVariable('TILEMODE', 1))
        time.sleep(0.4)

    def appearance(self, entity, layer, steel=False):
        retry(lambda: setattr(entity, 'Layer', layer))
        retry(lambda: setattr(entity, 'Color', 256))
        retry(lambda: setattr(entity, 'Linetype', 'ByLayer'))
        retry(lambda: setattr(entity, 'Lineweight', -1))
        return entity

    def line(self, x1, y1, x2, y2, steel=False, dashed=False):
        layer = 'reinforcement' if steel else 'line'
        if dashed:
            layer = 'projection'
        entity = retry(lambda: self.doc.ModelSpace.AddLine(self.point(x1, y1), self.point(x2, y2)))
        self.appearance(entity, layer, steel)
        return entity

    def polyline(self, vertices, closed=False, steel=False):
        coordinates = [value for x, y in vertices for value in (self.origin[0] + x, self.origin[1] + y)]
        entity = retry(lambda: self.doc.ModelSpace.AddLightWeightPolyline(array(coordinates)))
        retry(lambda: setattr(entity, 'Closed', closed))
        return self.appearance(entity, 'reinforcement' if steel else 'outline', steel)

    def rectangle(self, x1, y1, x2, y2, steel=False):
        return self.polyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], True, steel)

    def circle(self, x, y, radius, steel=False):
        entity = retry(lambda: self.doc.ModelSpace.AddCircle(self.point(x, y), radius))
        return self.appearance(entity, 'reinforcement' if steel else 'symbol', steel)

    def hatch(self, boundary, pattern, scale):
        entity = retry(lambda: self.doc.ModelSpace.AddHatch(0, pattern, True))
        retry(lambda: entity.AppendOuterLoop(objects([boundary])))
        entity.PatternScale = scale
        self.appearance(entity, 'hatch')
        retry(lambda: entity.Evaluate())
        return entity

    def text(self, value, x, y, centred=False):
        entity = retry(lambda: self.text_template.Copy())
        retry(lambda: setattr(entity, 'Scale', float(self.scale)))
        retry(lambda: setattr(entity, 'Text', value))
        retry(lambda: setattr(entity, 'Rotation', 0.0))
        lower, upper = retry(lambda: entity.GetBoundingBox())
        anchor = [(lower[0] + upper[0]) / 2, lower[1], 0] if centred else list(lower)
        retry(lambda: entity.Move(array(anchor), self.point(x, y)))
        return entity

    def command(self, command):
        if not command.endswith('\n'):
            command += '\n'
        retry(lambda: self.doc.SendCommand(command))
        time.sleep(0.15)
        deadline = time.monotonic() + 20
        while retry(lambda: self.doc.GetVariable('CMDACTIVE')):
            if time.monotonic() > deadline:
                raise RuntimeError('CAD command exceeded 20 seconds')
            time.sleep(0.1)

    def native(self, command, kind):
        before = retry(lambda: self.doc.ModelSpace.Count)
        self.command(command)
        after = retry(lambda: self.doc.ModelSpace.Count)
        matches = []
        for index in range(before, after):
            entity = retry(lambda: self.doc.ModelSpace.Item(index))
            if retry(lambda: entity.ObjectName) == kind:
                matches.append(entity)
        if len(matches) != 1:
            raise RuntimeError(f'Expected one {kind}, got {len(matches)}')
        return matches[0]

    def dimension(self, points, position):
        coordinates = [self.coordinate(point) for point in points]
        command = 'TDimMP\n' + '\n'.join(coordinates[:2] + [self.coordinate(position)] + coordinates[2:]) + '\n\n'
        entity = self.native(command, 'TDbDimension2')
        if self.scale is not None:
            entity.Scale = float(self.scale)
        # Preserve the native command default, including versions without ScaleFactors.
        return entity

    def leader(self, value, start, elbow, end):
        command = 'TLeader\n' + '\n'.join(self.coordinate(point) for point in [start, elbow, end]) + '\n\n\n'
        entity = self.native(command, 'TDbSymbMultiLeader')
        if self.scale is not None:
            entity.Scale = float(self.scale)
        entity.UpText = value
        entity.DownText = ''
        return entity

    def elevation(self, location, direction, value):
        command = 'TMElev\n' + self.coordinate(location) + '\n' + self.coordinate(direction) + '\n\n\n'
        entity = self.native(command, 'TDbSymbElevation')
        if self.scale is not None:
            entity.Scale = float(self.scale)
        entity.Text = value
        return entity



    def save(self):
        retry(lambda: self.doc.Save())
        time.sleep(0.3)


