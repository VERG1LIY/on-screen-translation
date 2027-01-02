"""Speech process. Exiting this process releases Whisper, VAD and all capture threads."""
from pathlib import Path
import queue
import json
import threading
from types import SimpleNamespace


def worker(conn, store, cfg, verify, stop):
    try:
        import tkinter as tk
        import ctypes
        # A private, non-inheritable Job keeps the translator tied to this speech worker.
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = ctypes.c_void_p
        job = ctypes.c_void_p(k.CreateJobObjectW(None, None))
        info = ctypes.create_string_buffer(144)  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, Win64
        ctypes.c_uint32.from_buffer(info, 16).value = 0x2000
        if job and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            k.AssignProcessToJobObject(job, ctypes.c_void_p(-1))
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

        overlay = None
        models = None
        invitations = []
        args.allow_pairing = invitations.append
        args.paired = lambda: events.put(("paired", None))
        args.observe = lambda model: events.put(("observed", model))
        serving = False
        unloading = None
        previous = None

        def release(key):
            try:
                models.unload(key)
                events.put(("released", key))
            except Exception as exc:
                events.put(("release_error", str(exc)))

        def screen_text(ticket, source):
            try:
                with models.completion(source, False) as response:
                    output = json.loads(response.read(65536))["choices"][0]["message"]["content"]
            except Exception:
                output = None
            events.put(("screen", (ticket, output)))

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
            nonlocal models, overlay, previous, serving, unloading
            try:
                if stop.is_set():
                    root.quit()
                    return
                while conn.poll():
                    command = conn.recv()
                    if command == "invite" and invitations and not stop.is_set():
                        conn.send(("code", invitations[0].issue()))
                    elif command == "cancel_invite" and invitations:
                        invitations[0].revoke()
                    elif isinstance(command, tuple) and command[0] == "screen":
                        if models and models.model_state()[0] and not stop.is_set():
                            threading.Thread(target=screen_text, args=command[1:], daemon=True).start()
                        else:
                            events.put(("screen", (command[1], None)))
                    elif command == "stop":
                        stop.set()
                        if overlay:
                            overlay.close()
                    elif command in ("translation", "speech") and models and not unloading:
                        if overlay:
                            overlay.close()
                        unloading = command
                        threading.Thread(target=release, args=(command,), daemon=True).start()
                    elif (command == "toggle" and serving and not stop.is_set()
                          and not unloading and all(models.model_state())):
                        if overlay:
                            overlay.close()
                        else:
                            overlay = DesktopOverlay(root, models, translation_pieces, closed)
                            events.put(("overlay", True))
                while not events.empty():
                    kind, data = events.get()
                    if kind == "observed":
                        models = data
                        continue
                    if kind == "ready":
                        serving = True
                        continue
                    if kind in ("released", "release_error"):
                        unloading = None
                        if kind == "release_error":
                            conn.send(("release_error", data))
                        previous = None
                        continue
                    if kind == "stopped":
                        root.quit()
                        return
                    conn.send((kind, data))
                if models and not stop.is_set():
                    pid, speech = models.model_state()
                    if serving and not pid and not models.translation_disabled.is_set():
                        # An idle translator can die without an active request.
                        # Wait for an in-flight GPU fallback to finish first.
                        if models.translation_lock.acquire(blocking=False):
                            try:
                                pid, speech = models.model_state()
                                if not pid:
                                    models.translation_disabled.set()
                            finally:
                                models.translation_lock.release()
                    state = (pid, speech, serving, models.backend_detail, unloading,
                             models.translation_disabled.is_set(), models.speech_disabled.is_set())
                    if state != previous:
                        if overlay and (not pid or not speech):
                            overlay.close()
                        conn.send(("models", state))
                        previous = state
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
