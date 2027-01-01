"""Runs only on disposable Windows CI desktops with local weights."""
import sys
import time
from PIL import ImageGrab


def verify(app, folder):
    log = folder / "check.log"
    def note(message):
        with log.open("a", encoding="utf-8") as f:
            print(message, file=f)

    def until(check, timeout=68):
        end = time.monotonic() + timeout
        while not check() and time.monotonic() < end:
            app.root.update()
            if app.error:
                raise RuntimeError(app.error)
            time.sleep(.025)
        assert check(), app.state.get()

    def screen(name):
        root = app.root
        for i in range(10):
            root.update()
            time.sleep(.04)
        x, y = root.winfo_rootx(), root.winfo_rooty()
        note(f"{name} {x} {y} {root.winfo_width()}x{root.winfo_height()}")
        if app.page == "settings":
            assert app.form.winfo_ismapped() and app.form.winfo_width() > 350
            assert len(app.pages["settings"].winfo_children()) == 2
        ImageGrab.grab((x, y, x + root.winfo_width(), y + root.winfo_height())).save(folder / ("preview-"+name+".png"))

    note("Main window ready")
    session = app.session
    try:
        until(lambda: session.ready)
        assert session.gate.active and "faster_whisper" not in sys.modules
        note("Chat without speech imports")
        app.source.insert(0, "Двое на банане")
        app.submit()
        until(lambda: app.result.get() == "Two on banana")
        assert app.root.clipboard_get() == "Two on banana"
        app.recolor(("#586bdb", False))
        screen("chat")
        app.recolor(("#e45126", True))
        screen("light")
        app.source.delete(0, "end")
        app.source.insert(0, "Какого хуя ты делаешь?!")
        app.submit()
        until(lambda: session.gate.latest is None)
        assert app.result.get() and app.root.clipboard_get() == app.result.get()
        note("HY-MT: " + app.result.get())
        app.recolor(("#586bdb", False))
        app.select("settings")
        screen("settings")
        app.recolor(("#e45126", True))
        screen("settings-light")
        app.recolor(("#34a879", False))
        note("Starting speech worker")
        app.select("voice")
        until(lambda: session.ready and session.child and session.child.is_alive())
        assert not session.gate.active and session.engine is None
        screen("voice")
        note("Whisper ready in worker")
        app.select("chat")
        until(lambda: session.ready and session.gate.active and session.child is None)
        assert "faster_whisper" not in sys.modules
        note("Worker stopped before chat restart")
        app.exit()
        until(lambda: not session.engine and not session.stopping)
        note("OST_CHECK_OK")
    finally:
        if not session.closed:
            app.exit()
            for _ in range(250):
                if not session.stopping:
                    break
                app.root.update()
                time.sleep(.05)
