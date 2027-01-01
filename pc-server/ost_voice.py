"""Speech process. Exiting this process releases Whisper, VAD and all capture threads."""
from pathlib import Path
import queue
import threading
from types import SimpleNamespace


def worker(conn, store, cfg, verify):
    try:
        import tkinter as tk
        from desktop import DesktopOverlay
        from server import serve, translation_pieces
        args = SimpleNamespace(models=Path(cfg.translation).parent, runtime=store.runtime,
                               llama=store.engine(), gpu_llama=store.engine(True),
                               backend=cfg.backend, profile=cfg.profile, force_verify=verify,
                               translation_path=Path(cfg.translation), whisper_path=Path(cfg.speech),
                               digest=cfg.digest)
        root = tk.Tk()
        root.withdraw()
        events = queue.SimpleQueue()
        stop = threading.Event()
        overlay = None
        models = None

        def run():
            try:
                serve(args, cfg.ip.strip() or "127.0.0.1", stop,
                      lambda text: events.put(("status", text)),
                      lambda code: events.put(("code", code)),
                      lambda engine: events.put(("ready", engine)))
            except InterruptedError:
                pass
            except Exception as exc:
                events.put(("error", str(exc)))
            finally:
                events.put(("stopped", None))

        def closed():
            nonlocal overlay
            overlay = None
            events.put(("overlay", False))

        def poll():
            nonlocal models, overlay
            try:
                while conn.poll():
                    command = conn.recv()
                    if command == "stop":
                        stop.set()
                        if overlay:
                            overlay.close()
                    elif command == "toggle" and models and not stop.is_set():
                        if overlay:
                            overlay.close()
                        else:
                            overlay = DesktopOverlay(root, models, translation_pieces, closed)
                            events.put(("overlay", True))
                while not events.empty():
                    kind, data = events.get()
                    if kind == "ready":
                        models = data
                        data = models.backend_detail
                    if kind == "stopped":
                        root.quit()
                        return
                    conn.send((kind, data))
            except (EOFError, OSError):
                stop.set()
                root.quit()
                return
            except Exception as error:
                stop.set()
                conn.send(("error", str(error)))
            root.after(100, poll)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            root.after(50, poll)
            root.mainloop()
        finally:
            stop.set()
            if overlay:
                overlay.close()
            thread.join()
            root.destroy()
    except Exception as exc:
        try:
            conn.send(("error", str(exc)))
        except OSError:
            pass
    finally:
        conn.close()
