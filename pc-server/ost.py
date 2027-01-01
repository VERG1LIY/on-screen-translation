"""Windows entry point for both modes. Keep audio libraries in the speech child."""
import multiprocessing
import os
import sys
import traceback
from pathlib import Path

if __name__ == "__main__":
    multiprocessing.freeze_support()

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).parent / "cs2"))


def run(folder, bundle, check):
    import ctypes
    from ost_config import Store
    from ost_ui import Interface
    import winclip
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    mutex = winclip.mutex(None, False, r"Local\OST-CS2-Text-v1")
    if not mutex or ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "OST уже запущен. Проверьте трей и закройте отдельный переводчик CS2.", "OST", 64)
        return
    try:
        app = Interface(Store(folder, bundle), check)
        if check:
            from ost_smoke import verify
            verify(app, folder)
        else:
            app.root.mainloop()
    finally:
        winclip.close_handle(mutex)


if __name__ == "__main__":
    bundle = Path(__file__).resolve().parent
    folder = Path(sys.executable).parent if getattr(sys, "frozen", False) else bundle
    check = "--check-ost" in sys.argv and os.environ.get("GITHUB_ACTIONS") == "true"
    if check:
        import faulthandler
        stream = (folder / "check.log").open("a", encoding="utf-8", buffering=1)
        sys.stderr = sys.stdout = stream
        faulthandler.enable(stream)
        faulthandler.dump_traceback_later(115, file=stream)
        print("Starting integration check")
    try:
        run(folder, bundle, check)
    except Exception:
        if check:
            traceback.print_exc()
            sys.exit(1)
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, traceback.format_exc()[-1200:], "Ошибка OST", 16)
        sys.exit(1)
