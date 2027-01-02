"""Runs only on disposable Windows CI desktops with local weights."""
import sys
import ctypes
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

    def alive(pid):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = ctypes.c_void_p(kernel.OpenProcess(0x100000, False, pid))
        if not handle:
            assert ctypes.get_last_error() == 87
            return False
        try:
            return kernel.WaitForSingleObject(handle, 0) == 258
        finally:
            kernel.CloseHandle(handle)

    def verify_lamps(translation, speech):
        assert session.lights == dict(translation=translation, speech=speech), session.lights
        for key, state in session.lights.items():
            button = app.lamps[key]
            assert button.cget("image") is app.lamp_images[state]
            assert button.winfo_ismapped() and button.winfo_height() >= 26
            assert (button.cget("state") == "normal") == (state == "on")
        note(f"Translation={translation}, speech={speech}, llama PID={session.translator_pid}")

    def verify_region(label):
        import tkinter as tk
        import re
        region = app.region
        sample = tk.Toplevel(app.root)
        sample.overrideredirect(True)
        sample.geometry("600x250+50+85")
        sample.attributes("-topmost", True)
        canvas = tk.Canvas(sample, bg="#f4f6fb", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_text(40, 60, anchor="w", text="More new products",
                           font=("Segoe UI", 26, "bold"), fill="#1e293b")
        canvas.create_rectangle(265, 132, 572, 213, fill="#344b66", outline="")
        canvas.create_text(420, 170, text="Learn more", font=("Segoe UI", 21), fill="white")
        previous = app.root.clipboard_get()
        try:
            app.root.update()
            time.sleep(.25)
            ImageGrab.grab((50,85,650,335)).save(folder / "preview-source.png")
            app.events.put("screen")
            until(lambda: region.win and region.win.winfo_ismapped())
            c = region.canvas
            c.event_generate("<ButtonPress-1>", x=50-region.left,y=85-region.top)
            c.event_generate("<B1-Motion>", x=650-region.left,y=335-region.top)
            c.event_generate("<ButtonRelease-1>", x=650-region.left,y=335-region.top)
            until(lambda: region.frame is not None and not region.task and not region.pending)
            app.root.update()
            time.sleep(.3)
            note("OCR: " + repr(region.cache))
            ImageGrab.grab((50,85,650,335)).save(folder / ("preview-"+label+".png"))
            assert len(region.cache) >= 2 and sum(bool(re.search("[А-Яа-яЁё]", t))
                                                  for t in region.cache.values()) >= 2
            assert previous == app.root.clipboard_get()
            c.event_generate("<ButtonPress-1>", x=24,y=24)
            assert region.win is None
        finally:
            region.close()
            sample.destroy()

    note("Main window ready")
    session = app.session
    try:
        until(lambda: session.ready)
        assert session.gate.active and "faster_whisper" not in sys.modules
        verify_lamps("on", "off")
        note("Chat without speech imports")
        app.source.insert(0, "Двое на банане")
        app.submit()
        until(lambda: app.result.get() == "Two on banana")
        assert app.root.clipboard_get() == "Two on banana"
        app.recolor(("#586bdb", False))
        screen("chat")
        verify_region("region")
        assert "faster_whisper" not in sys.modules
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
        old_pid = session.translator_pid
        app.lamps["translation"].invoke()
        until(lambda: not session.stopping and not session.cfg)
        assert not alive(old_pid) and not session.gate.active
        app.select("chat")
        verify_lamps("off", "off")
        assert app.store.load().blocked() and not session.cfg
        screen("off")
        app.power.invoke()
        until(lambda: session.ready)
        verify_lamps("on", "off")
        note("Starting speech worker")
        app.select("voice")
        until(lambda: session.ready and session.child and session.child.is_alive())
        assert not session.gate.active and session.engine is None
        screen("voice")
        # A synthetic code, unrelated to any real installation.
        app.show_invite("OST3:192.168.1.8:" + "0"*64 + ":" + "a"*32)
        app.root.update()
        assert app.invite_window.winfo_ismapped()
        app.dismiss_invite()
        note("QR dialog rendered and dismissed")
        verify_lamps("on", "on")
        child, pid = session.child.pid, session.translator_pid
        app.lamps["speech"].invoke()
        until(lambda: session.partial)
        verify_lamps("on", "off")
        assert session.child.pid == child and session.translator_pid == pid and alive(pid)
        assert app.overlay.cget("state") == "disabled"
        note("Whisper unload_model verified, kept same translator and worker")
        app.select("settings")
        app.select("voice")
        screen("paused")
        verify_region("region-voice")
        verify_lamps("on", "off")
        app.recolor(("#586bdb", True))
        app.power.invoke()
        until(lambda: session.ready)
        assert not alive(child) and not alive(pid)
        verify_lamps("on", "on")
        screen("voice-light")
        child, pid = session.child.pid, session.translator_pid
        app.lamps["translation"].invoke()
        until(lambda: session.partial)
        verify_lamps("off", "on")
        assert session.child.pid == child and not alive(pid)
        note("Translator exited, native Whisper still loaded")
        screen("speech-only")
        app.lamps["speech"].invoke()
        until(lambda: session.child is None)
        assert not alive(child)
        verify_lamps("off", "off")
        app.power.invoke()
        until(lambda: session.ready)
        verify_lamps("on", "on")
        child, pid = session.child.pid, session.translator_pid
        app.select("chat")
        until(lambda: session.ready and session.gate.active and session.child is None)
        assert "faster_whisper" not in sys.modules
        assert not alive(child) and not alive(pid)
        note("Worker stopped before chat restart")
        verify_lamps("on", "off")
        session.engine.process.terminate()
        deadline = time.monotonic() + 8
        while session.cfg and time.monotonic() < deadline:
            app.root.update()
            time.sleep(.025)
        assert app.error and not session.cfg and not session.gate.active
        verify_lamps("off", "off")
        note("Unexpected translator exit detected")
        app.power.invoke()
        until(lambda: session.ready)
        verify_lamps("on", "off")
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
