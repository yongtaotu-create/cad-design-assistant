"""Extend the existing drawing helper with explicit sessions and bulk operations."""

import importlib.util
import json
import math
import time
import uuid
from pathlib import Path

LEGACY_PATH = Path(__file__).resolve().parents[1] / "vendor/legacy_cad_runtime.py"
spec = importlib.util.spec_from_file_location("legacy_cad_runtime", LEGACY_PATH)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
retry = legacy.retry
array = legacy.array


class Drawing(legacy.Drawing):
    def __init__(self, app, doc, origin=(0, 0), scale=None, text_template_handle=None, layer_map=None):
        self.app = app
        self.doc = doc
        self.origin = origin
        self.scale = scale
        self.layer_map = layer_map or {}
        self.text_template = retry(lambda: doc.HandleToObject(text_template_handle)) if text_template_handle else None
        if retry(lambda: doc.GetVariable("CMDACTIVE")):
            raise RuntimeError("CAD has an unfinished command")

    def appearance(self, entity, layer, steel=False):
        return super().appearance(entity, self.layer_map.get(layer, "0"), steel)

    def text(self, value, x, y, centred=False):
        if self.text_template is None:
            raise ValueError("Select an existing native text prototype handle for this drawing")
        if self.scale is None:
            raise ValueError("Native text copying requires an explicit project scale")
        return super().text(value, x, y, centred)

    def command(self, command):
        if retry(lambda: self.app.ActiveDocument.FullName) != retry(lambda: self.doc.FullName):
            raise RuntimeError("The requested work drawing is no longer active")
        token = uuid.uuid4().hex
        if not command.endswith("\n"):
            command += "\n"
        command += '(setvar "USERS5" "' + token + '")(princ)\n'
        retry(lambda: self.doc.SendCommand(command))
        deadline = time.monotonic() + 25
        while retry(lambda: self.doc.GetVariable("USERS5")) != token:
            if time.monotonic() >= deadline:
                raise TimeoutError("CAD command did not reach its completion marker")
            time.sleep(0.02)

    def batch_lines(self, lines, layer="0", lineweight=-1):
        """Create the same ByLayer LINE entities as line(), in one CAD-side batch."""
        layer = self.layer_map.get(layer, layer)
        retry(lambda: self.doc.Layers.Item(layer))
        encoded_layer = json.dumps(layer, ensure_ascii=False)
        records = []
        for x1, y1, x2, y2 in lines:
            if not all(math.isfinite(value) for value in (x1, y1, x2, y2, *self.origin)):
                raise ValueError("Line coordinates must be finite numbers")
            start = " ".join(repr(float(value)) for value in (self.origin[0] + x1, self.origin[1] + y1, 0))
            end = " ".join(repr(float(value)) for value in (self.origin[0] + x2, self.origin[1] + y2, 0))
            records.append(f'((0 . "LINE") (8 . {encoded_layer}) (62 . 256) (6 . "ByLayer") (370 . {lineweight}) (10 {start}) (11 {end}))')
        if not records:
            return
        folder = Path(retry(lambda: self.doc.FullName)).parent
        payload = folder / ("batch-lines-" + uuid.uuid4().hex + ".txt")
        status = payload.with_suffix(".result")
        payload.write_text("\n".join(records) + "\n", encoding="gb18030")
        encoded_input = json.dumps(payload.as_posix(), ensure_ascii=False)
        encoded_output = json.dumps(status.as_posix(), ensure_ascii=False)
        program = f"""((lambda (/ cd_f cd_s cd_e cd_created cd_failed cd_result)
          (setq cd_f (open {encoded_input} "r"))
          (setq cd_result
            (vl-catch-all-apply
              '(lambda ()
                (while (and (not cd_failed) (setq cd_s (read-line cd_f)))
                  (setq cd_e (entmakex (read cd_s)))
                  (if cd_e
                    (setq cd_created (cons cd_e cd_created))
                    (setq cd_failed T))))
              nil))
          (close cd_f)
          (setq cd_failed (or cd_failed (vl-catch-all-error-p cd_result)))
          (if cd_failed (foreach cd_e cd_created (entdel cd_e)))
          (setq cd_f (open {encoded_output} "w"))
          (write-line (itoa (if cd_failed -1 (length cd_created))) cd_f)
          (close cd_f)
          (princ)))"""
        self.command(program)
        if int(status.read_text().strip()) != len(records):
            raise RuntimeError("Batch line creation failed and was rolled back")

    def snapshot(self, destination):
        """Read handle, real object class and layer in a single CAD-side traversal."""
        destination = Path(destination)
        if destination.exists():
            raise FileExistsError(destination)
        encoded = json.dumps(destination.as_posix(), ensure_ascii=False)
        command = '(progn (vl-load-com) (setq cd_f (open ' + encoded + ' "w")) (vlax-for cd_e (vla-get-ModelSpace (vla-get-ActiveDocument (vlax-get-acad-object))) (write-line (strcat (vla-get-Handle cd_e) "\\t" (vla-get-ObjectName cd_e) "\\t" (vla-get-Layer cd_e)) cd_f)) (close cd_f) (setq cd_f nil cd_e nil) (princ))'
        self.command(command)
        return [line.split("\t") for line in destination.read_text(encoding="gb18030").splitlines()]

    def patch_properties(self, changes):
        """Validate all expected values before editing, and roll back a partial failure."""
        prepared = []
        for change in changes:
            entity = retry(lambda: self.doc.HandleToObject(change["handle"]))
            if retry(lambda: entity.ObjectName) != change["type"]:
                raise ValueError("Patch object type differs from its precondition")
            value = retry(lambda: getattr(entity, change["property"]))
            if value != change["before"]:
                raise ValueError("Patch property differs from its precondition")
            prepared.append((entity, change, value))
        retry(lambda: self.doc.StartUndoMark())
        applied = []
        try:
            for entity, change, before in prepared:
                retry(lambda: setattr(entity, change["property"], change["after"]))
                applied.append((entity, change, before))
        except Exception:
            for entity, change, before in reversed(applied):
                retry(lambda: setattr(entity, change["property"], before))
            raise
        finally:
            retry(lambda: self.doc.EndUndoMark())


def preview(drawing, sheets, output_dir):
    """Adapt the existing preview helper to caller-supplied layouts and sheet windows."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    doc = drawing.doc
    original_layout = retry(lambda: doc.ActiveLayout)
    background = retry(lambda: doc.GetVariable("BACKGROUNDPLOT"))
    property_names = [
        "ConfigName", "CanonicalMediaName", "PlotType", "StandardScale",
        "UseStandardScale", "CenterPlot", "PlotRotation", "StyleSheet",
        "PlotWithPlotStyles", "PlotWithLineweights",
    ]
    outputs = []
    try:
        drawing.command('(setvar "BACKGROUNDPLOT" 0)')
        for sheet in sheets:
            layout = retry(lambda: doc.Layouts.Item(sheet["layout"]))
            retry(lambda: setattr(doc, "ActiveLayout", layout))
            settings = {name: retry(lambda: getattr(layout, name)) for name in property_names}
            window = retry(lambda: layout.GetWindowToPlot())
            destination = output_dir / (sheet["number"] + ".pdf")
            try:
                retry(lambda: layout.RefreshPlotDeviceInfo())
                retry(lambda: setattr(layout, "ConfigName", sheet["plotter"]))
                retry(lambda: layout.RefreshPlotDeviceInfo())
                for name, value in [
                    ("CanonicalMediaName", sheet["media"]),
                    ("UseStandardScale", True),
                    ("StandardScale", sheet.get("standard_scale", 0)),
                    ("CenterPlot", True),
                    ("PlotRotation", sheet.get("rotation", 0)),
                    ("StyleSheet", sheet["style"]),
                    ("PlotWithPlotStyles", True),
                    ("PlotWithLineweights", True),
                ]:
                    retry(lambda: setattr(layout, name, value))
                bounds = sheet["window"]
                retry(lambda: layout.SetWindowToPlot(array(bounds[:2]), array(bounds[2:])))
                retry(lambda: setattr(layout, "PlotType", 4))
                if not retry(lambda: doc.Plot.PlotToFile(str(destination))):
                    raise RuntimeError("Plot failed for " + sheet["number"])
                outputs.append(str(destination))
            finally:
                original_config = settings.pop("ConfigName")
                retry(lambda: setattr(layout, "ConfigName", original_config))
                retry(lambda: layout.RefreshPlotDeviceInfo())
                for name, value in settings.items():
                    retry(lambda: setattr(layout, name, value))
                retry(lambda: layout.SetWindowToPlot(array(window[0]), array(window[1])))
    finally:
        retry(lambda: setattr(doc, "ActiveLayout", original_layout))
        drawing.command(f'(setvar "BACKGROUNDPLOT" {background})')
    return outputs
