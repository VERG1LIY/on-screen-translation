"""Integration check for an isolated Windows runner. Uses its own test clipboard."""
import os
from pathlib import Path
import runpy
import sys
import time

if __name__ != "__main__" or os.name != "nt" or os.getenv("GITHUB_ACTIONS") != "true":
    raise SystemExit("Only run in a disposable Windows CI session.")

server = Path(__file__).resolve().parents[1]
exe = server / "Start-CS2.exe"
sys.path.insert(0, str(exe))
ns = runpy.run_path(str(exe), run_name="ost_test")
import tkinter as tk
import winclip
from chat import Engine

root = tk.Tk()
app = ns["App"](root, server.parent)
try:
    app.sound.set(False)
    def until(check, timeout):
        deadline = time.monotonic() + timeout
        while not check() and time.monotonic() < deadline:
            root.update()
            time.sleep(.025)
        assert check(), app.status.cget("text")

    until(lambda: app.gate.active, 150)
    assert not ({"faster_whisper", "numpy", "sounddevice", "server"} & set(sys.modules))
    assert winclip.image_name(os.getpid()).lower().startswith("python")
    root.clipboard_clear()
    root.clipboard_append("посторонний текст")
    root.update()
    until(lambda: app.rev == winclip.sequence(), 3)
    assert app.gate.latest is None
    assert root.clipboard_get() == "посторонний текст"
    app.entry.insert(0, "Какого хуя ты делаешь?!")
    app.submit()
    until(lambda: app.gate.latest is None, 25)
    result = root.clipboard_get()
    assert app.preview.cget("text") == result and "посторонний" not in result, result
    print("HY-MT result:", result)
    # Exercise actual read/write on a disposable desktop. Simulate only game identity.
    from unittest.mock import patch
    with patch.object(winclip, "image_name", return_value="cs2.exe"), \
         patch.object(winclip, "foreground", return_value=root.winfo_id()):
        root.clipboard_clear()
        root.clipboard_append("двое на банане")
        root.update()
        until(lambda: app.rev == winclip.sequence() and app.gate.latest is None, 5)
        assert root.clipboard_get() == "Two on banana", app.status.cget("text")
    app.pause()
    assert not app.gate.active
finally:
    app.close()
    assert app.engine.process is None or app.engine.process.poll() is not None

