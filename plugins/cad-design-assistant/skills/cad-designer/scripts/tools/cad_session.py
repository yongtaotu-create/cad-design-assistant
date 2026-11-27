"""Run drawing and checking jobs in the user's foreground TArch session."""

import argparse
import csv
import hashlib
import json
import runpy
import subprocess
import sys
import time
import traceback
from pathlib import Path

# Final DWG format codes with the six-byte ACnnnn signature (Autodesk Support).
DWG_HEADERS = frozenset({
    "AC1002", "AC1003", "AC1004", "AC1006", "AC1009", "AC1012", "AC1014",
    "AC1015", "AC1018", "AC1021", "AC1024", "AC1027", "AC1032",
})


def normalize_dwg_limit(value):
    if isinstance(value, str):
        header = value.strip().upper()
        if header in DWG_HEADERS:
            return header
    raise ValueError("Device max_dwg_header must be a known six-byte DWG format code (e.g. AC1027)")


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def acad_pids():
    result = subprocess.run(["tasklist", "/fi", "imagename eq acad.exe", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True)
    return [int(row[1]) for row in csv.reader(result.stdout.splitlines()) if len(row) > 1 and row[0].lower() == "acad.exe"]


class Session:
    def __init__(self, app, config, folder):
        self.app = app
        self.config = config
        self.folder = folder
        self.documents = []
        self.sources = {}

    def new(self, name):
        from cad_runtime import retry

        if Path(name).name != name:
            raise ValueError("New drawing names must stay inside the job directory")
        destination = self.folder / name
        if destination.exists():
            raise FileExistsError(destination)
        doc = retry(lambda: self.app.Documents.Add(self.config["tarch_template"]))
        self.documents.append(doc)
        retry(lambda: doc.SaveAs(str(destination)))
        return doc

    def open_copy(self, source, name=None):
        import shutil
        from cad_runtime import retry

        maximum = normalize_dwg_limit(self.config.get("max_dwg_header"))
        source = Path(source).resolve(strict=True)
        name = name or source.name
        if Path(name).name != name:
            raise ValueError("Work copies must stay inside the job directory")
        destination = self.folder / name
        source_key = str(source)

        # Validate the exact prefix written to the work copy. Reopening the
        # source path for the copy could select a replacement drawing.
        with source.open("rb") as incoming:
            prefix = incoming.read(6)
            header = prefix.decode("ascii", errors="replace")
            if header not in DWG_HEADERS:
                raise ValueError(f"Unrecognized DWG header: {source}")
            if header > maximum:
                raise ValueError(f"DWG {header} exceeds this target's supported {maximum}: {source}")

            digest = hashlib.sha256(prefix)
            staged = destination.open("xb")
            try:
                with staged:
                    staged.write(prefix)
                    for chunk in iter(lambda: incoming.read(1024 * 1024), b""):
                        staged.write(chunk)
                        digest.update(chunk)
                source_hash = digest.hexdigest()
                if self.sources.get(source_key, source_hash) != source_hash:
                    raise RuntimeError(f"Source file changed during the CAD job: {source}")
                shutil.copystat(source, destination)
            except BaseException:
                destination.unlink(missing_ok=True)
                raise
        self.sources[source_key] = source_hash
        doc = retry(lambda: self.app.Documents.Open(str(destination), False))
        self.documents.append(doc)
        return doc


def connect_foreground(config, expected_pid=None, timeout=60):
    import pythoncom
    import win32com.client

    try:
        return win32com.client.GetActiveObject(config["progid"])
    except pythoncom.com_error as error:
        if expected_pid is not None or error.hresult != -2147221021:
            raise

    launcher = Path(config.get("desktop_launcher", ""))
    if not launcher.is_file():
        raise RuntimeError("Open foreground TArch, or configure its actual desktop_launcher path")
    startup = subprocess.STARTUPINFO()
    startup.dwFlags = subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 1
    subprocess.Popen([str(launcher)], startupinfo=startup)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return win32com.client.GetActiveObject(config["progid"])
        except pythoncom.com_error as error:
            if error.hresult != -2147221021:
                raise
            pythoncom.PumpWaitingMessages()
            time.sleep(0.2)
    raise TimeoutError("Foreground TArch did not register its CAD connection before the timeout")


def foreground_worker(request_path, expected_pid=None, timeout=60):
    """Reuse the desktop workflow, preserving named user documents and source files."""
    import pythoncom
    import win32process
    from cad_runtime import Drawing, retry

    request = load_json(request_path)
    folder = Path(request_path).parent
    config = request["machine"]
    app = None
    session = None
    previous = None
    previous_state = None
    began = time.perf_counter()
    result = {"ok": False, "mode": "foreground"}

    def document_states():
        rows = []
        for index in range(retry(lambda: app.Documents.Count)):
            doc = retry(lambda: app.Documents.Item(index))
            rows.append({
                "path": retry(lambda: doc.FullName),
                "saved": bool(retry(lambda: doc.Saved)),
                "dbmod": retry(lambda: doc.GetVariable("DBMOD")),
                "model_entities": retry(lambda: doc.ModelSpace.Count),
                "paper_entities": retry(lambda: doc.PaperSpace.Count),
            })
        return rows

    pythoncom.CoInitialize()
    try:
        app = connect_foreground(config, expected_pid, timeout)
        pid = win32process.GetWindowThreadProcessId(retry(lambda: app.HWND))[1]
        if expected_pid is not None and pid != expected_pid:
            raise RuntimeError("Foreground COM process differs from the requested PID")
        profile = retry(lambda: app.Preferences.Profiles.ActiveProfile)
        if profile.casefold() != config["profile"].casefold():
            raise RuntimeError(f"Foreground TArch profile differs from the device configuration: {profile}")
        result.update(pid=pid, profile=profile)
        if retry(lambda: app.Documents.Count):
            previous = retry(lambda: app.ActiveDocument)
            if retry(lambda: previous.GetVariable("CMDACTIVE")):
                raise RuntimeError("The foreground document has an unfinished command")
            previous_path = retry(lambda: previous.FullName)
            previous_state = {
                "path": previous_path,
                "model_entities": retry(lambda: previous.ModelSpace.Count),
                "paper_entities": retry(lambda: previous.PaperSpace.Count),
            }
        before = document_states()
        result["existing_documents_before"] = before
        retry(lambda: setattr(app, "Visible", True))
        session = Session(app, config, folder)
        runpy.run_path(request["job"], init_globals={"session": session, "Drawing": Drawing, "retry": retry, "RUN_DIR": folder}, run_name="__cad_job__")
        for source, digest in session.sources.items():
            with Path(source).open("rb") as incoming:
                if hashlib.file_digest(incoming, "sha256").hexdigest() != digest:
                    raise RuntimeError(f"Source file changed during the foreground job: {source}")
        result.update(ok=True, sources_unchanged=session.sources)
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        if session is not None:
            for doc in reversed(session.documents):
                try:
                    retry(lambda: doc.Close(False))
                except pythoncom.com_error as error:
                    if error.hresult != -2147417848:
                        result.setdefault("cleanup_errors", []).append(str(error))
                        result["ok"] = False
        if previous is not None and session is not None:
            try:
                try:
                    retry(lambda: previous.Activate())
                except pythoncom.com_error as error:
                    empty_start = not previous_state["path"] and previous_state["model_entities"] == 0 and previous_state["paper_entities"] <= 1
                    if error.hresult != -2147417848 or not empty_start:
                        raise
                    previous = retry(lambda: app.Documents.Add(config["tarch_template"]))
                    result["empty_start_drawing_recreated"] = True
                result["restored_active_document"] = retry(lambda: previous.FullName)
                after = document_states()
                result["existing_documents_after"] = after
                result["existing_document_states_match"] = before == after
                before_named = [row for row in before if row["path"]]
                after_named = [row for row in after if row["path"]]
                if before_named != after_named:
                    raise RuntimeError("A pre-existing named drawing changed during the foreground job")
            except Exception:
                result["restore_error"] = traceback.format_exc()
                result["ok"] = False
        result["wall_seconds"] = time.perf_counter() - began
        write_json(folder / "result.json", result)
        pythoncom.CoUninitialize()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--registry", type=Path, required=True, help="Explicit local device JSON")
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--desktop-pid", type=int, help="Require this foreground CAD PID before editing")
    parser.add_argument("--check", action="store_true", help="Inspect configured paths and the running desktop CAD without editing")
    args = parser.parse_args()
    registry = load_json(args.registry)
    machine = registry["machine"]
    machine["execution_mode"] = "foreground"
    if args.check:
        import pythoncom
        import win32com.client
        import win32process

        checks = {key: {"path": machine[key], "exists": Path(machine[key]).exists()} for key in ("autocad", "python", "tarch_template", "tarch_modules")}
        pythoncom.CoInitialize()
        try:
            app = win32com.client.GetActiveObject(machine["progid"])
            checks["desktop"] = {"pid": win32process.GetWindowThreadProcessId(app.HWND)[1], "version": app.Version, "profile": app.ActiveDocument.GetVariable("CPROFILE")}
        except pythoncom.com_error as error:
            checks["desktop"] = {"available": False, "error": str(error)}
        finally:
            pythoncom.CoUninitialize()
        print(json.dumps(checks, ensure_ascii=True, indent=2))
        return
    if not args.job or not args.run_dir:
        parser.error("--job and --run-dir are required")
    try:
        machine["max_dwg_header"] = normalize_dwg_limit(machine.get("max_dwg_header"))
    except ValueError as error:
        parser.error(str(error))
    args.run_dir.mkdir(parents=True, exist_ok=False)
    args.run_dir = args.run_dir.resolve()
    (args.run_dir / "logs").mkdir()
    request = {
        "machine": machine,
        "job": str(args.job.resolve(strict=True)),
        "before_pids": acad_pids(),
        "tool_sha256": {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in [Path(__file__), Path(__file__).with_name("cad_runtime.py"), args.job.resolve()]},
    }
    request_path = args.run_dir / "request.json"
    write_json(request_path, request)
    result = foreground_worker(request_path, args.desktop_pid, args.timeout)
    result["existing_pids_preserved"] = set(request["before_pids"]).issubset(acad_pids())
    if not result["existing_pids_preserved"]:
        result["ok"] = False
        result["preservation_error"] = "A pre-existing CAD PID disappeared during the job"
    write_json(args.run_dir / "result.json", result)
    print(json.dumps(result, ensure_ascii=True))
    if not result.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
