"""Mutually exclusive modes. All state changes run on the Windows UI thread."""
from concurrent.futures import ThreadPoolExecutor
import multiprocessing as mp
from pathlib import Path
import winsound
import time

from chat import Engine, Gate
from ost_voice import worker
import winclip


class Session:
    def __init__(self, root, store, notify):
        self.root, self.store, self.notify = root, store, notify
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.clip = winclip.Clipboard()
        self.gate = Gate()
        self.engine = self.child = self.pipe = self.work = None
        self.rev = winclip.sequence()
        self.generation = 0
        self.closed = self.stopping = self.ready = False
        self.cfg = self.pending = None
        self.lights = {"translation": "off", "speech": "off"}
        self.translator_pid = self.unloading = None
        self.partial = False
        self.tick()

    def indicators(self, translation, speech):
        state = dict(translation=translation, speech=speech)
        if state != self.lights:
            self.lights = state
            self.notify("lights", state)

    def stop_model(self, key):
        if self.stopping or self.unloading or self.lights.get(key) != "on":
            return
        other = "speech" if key == "translation" else "translation"
        if not self.child or self.lights[other] == "off":
            self.switch(None)
            return
        self.ready = False
        self.unloading = key
        self.indicators(**{**self.lights, key: "busy"})
        self.notify("releasing", key)
        self.command(key)

    def voice_state(self, data):
        pid, speech, serving, backend, releasing, no_translation, no_speech = data
        self.translator_pid = pid
        translation = "on" if pid else ("off" if no_translation else "busy")
        recognition = "on" if speech else "off"
        if self.unloading:
            done = (self.unloading == "translation" and no_translation and not pid
                    or self.unloading == "speech" and no_speech and not speech)
            if releasing or not done:
                return
            self.unloading = None
        self.indicators(translation, recognition)
        self.partial = bool(serving and (no_translation or no_speech or not speech))
        self.ready = bool(serving and pid and speech and not self.partial)
        if self.ready:
            self.notify("ready", backend)
        elif self.partial:
            self.notify("partial", "Перевод" if not pid else "Распознавание")
            if not (pid or speech):
                self.switch(None)
        else:
            self.notify("loading", "voice")

    def switch(self, cfg, verify=False):
        self.pending = (cfg, verify) if cfg else None
        self.stop()

    def stop(self):
        if self.stopping:
            return
        self.generation += 1
        self.stopping = True
        self.ready = False
        self.partial = False
        self.unloading = None
        self.indicators(**{k: "busy" if v != "off" else "off" for k,v in self.lights.items()})
        self.gate.reset()
        self.notify("stopping", None)
        if self.work:
            self.work.cancel()
        if self.child:
            self.deadline = time.monotonic() + 15
            self.signal.set()
            self.command("stop")
        elif self.engine:
            # Close immediately to unblock any pending HTTP read.
            self.engine.close()
            self.engine = None
            self.wait(self.pool.submit(lambda: None), lambda _: self.stopped())
        else:
            self.stopped()

    def stopped(self):
        self.translator_pid = self.unloading = None
        self.partial = False
        self.indicators("off", "off")
        self.cfg = None
        self.stopping = False
        self.notify("stopped", None)
        if self.closed:
            self.clip.close()
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.root.destroy()
        elif self.pending:
            cfg, verify = self.pending
            self.pending = None
            try:
                self.launch(cfg, verify)
            except Exception as exc:
                self.cfg = None
                self.indicators("off", "off")
                self.notify("error", str(exc))

    def launch(self, cfg, verify):
        cfg.validate_mode()
        if not self.store.engine().is_file():
            raise FileNotFoundError("Не найден встроенный llama.cpp")
        self.store.save(cfg)
        self.cfg = cfg
        self.indicators("busy", "busy" if cfg.mode == "voice" else "off")
        self.notify("loading", cfg.mode)
        if cfg.mode == "voice":
            context = mp.get_context("spawn")
            parent, child = context.Pipe()
            self.signal = context.Event()
            process = context.Process(target=worker, args=(child, self.store, cfg, verify, self.signal))
            try:
                process.start()
            except Exception:
                parent.close()
                raise
            finally:
                child.close()
            self.pipe, self.child = parent, process
        else:
            files = (self.store.engine(), Path(cfg.translation),
                     self.store.runtime / "translation-model.sha256.json")
            self.engine = Engine(self.store.install, files=files, digest=cfg.digest)
            self.wait(self.pool.submit(self.engine.start), self.chat_ready)

    def wait(self, future, handler, ticket=None):
        ticket = self.generation if ticket is None else ticket
        if future.cancelled() or ticket != self.generation:
            return
        if future.done():
            handler(future)
        else:
            self.root.after(70, self.wait, future, handler, ticket)

    def chat_ready(self, future):
        if future.exception():
            self.engine.close()
            self.engine = self.cfg = None
            self.indicators("off", "off")
            self.notify("error", str(future.exception()) or "Не удалось загрузить модель")
            return
        if self.engine.process.poll() is not None:
            self.failed_chat()
            return
        self.translator_pid = self.engine.process.pid
        self.indicators("on", "off")
        self.ready = True
        self.rev = winclip.sequence()
        self.gate.reset(True)
        self.notify("ready", "CPU · 1 поток")

    def failed_chat(self):
        self.notify("error", "Процесс перевода завершился")
        self.switch(None)

    def command(self, value):
        try:
            if self.pipe:
                self.pipe.send(value)
        except (BrokenPipeError, OSError):
            pass

    def voice_events(self):
        while self.pipe:
            try:
                if not self.pipe.poll():
                    break
                kind, data = self.pipe.recv()
            except (EOFError, OSError):
                break
            if self.stopping:
                continue
            if kind in ("screen", "paired", "code"):
                self.notify(kind, data)
            elif kind == "models":
                self.voice_state(data)
            elif kind == "release_error":
                self.unloading = None
                self.notify("error", data)
                self.switch(None)
            elif kind == "error":
                self.notify("error", data)
                self.switch(None)
            elif not self.unloading and not self.partial:
                self.notify(kind, data)

    def tick(self):
        if self.child:
            self.voice_events()
            if self.stopping and self.child.is_alive() and time.monotonic() > self.deadline:
                self.child.terminate()
            if not self.child.is_alive():
                self.voice_events()
                self.pipe.close()
                self.child.join()
                code = self.child.exitcode
                self.child.close()
                self.child = self.pipe = None
                self.ready = False
                if code and not self.stopping:
                    self.notify("error", "Процесс субтитров завершился с ошибкой " + str(code))
                self.stopped()
                if self.closed:
                    return
        if self.gate.active and self.engine.process.poll() is not None:
            self.failed_chat()
        if self.gate.active:
            rev = winclip.sequence()
            if self.rev != rev:
                self.rev = rev
                self.cancel()
                self.capture(rev, self.generation)
        self.root.after(180, self.tick)

    def cancel(self):
        if self.work:
            self.work.cancel()
        self.gate.latest = None

    def capture(self, rev, ticket, retry=0):
        if (not self.gate.active or ticket != self.generation or self.rev != rev
                or rev != winclip.sequence()):
            return
        snap = winclip.snapshot()
        if snap.revision != rev:
            return
        try:
            job = self.gate.accept(snap, lambda: self.clip.read(snap))
        except BlockingIOError:
            if retry < 5:
                self.root.after(35, self.capture, rev, ticket, retry+1)
            return
        if job:
            self.translate(job)
        else:
            self.notify("hint", "Готово")

    def submit(self, text):
        if not self.gate.active:
            return
        self.cancel()
        snap = winclip.snapshot()
        self.rev = snap.revision
        job = self.gate.manual(snap, text)
        if job:
            self.translate(job)
        else:
            self.notify("hint", "Введите одну строку на русском до 200 символов")

    def translate(self, job):
        self.notify("hint", "Перевожу…")
        self.work = self.pool.submit(self.engine.translate, job.text)
        self.wait(self.work, lambda f: self.finish(job, f))

    def finish(self, job, future, retry=0):
        if job is not self.gate.latest:
            return
        try:
            text = future.result()
            done = self.clip.publish(self.gate, job, text)
        except BlockingIOError:
            if retry < 5:
                self.root.after(35, self.finish, job, future, retry+1)
                return
            done = False
        except Exception:
            self.gate.latest = None
            self.notify("hint", "Ошибка перевода. Проверьте модель и повторите.")
            return
        self.gate.latest = None
        if done:
            self.rev = winclip.sequence()
            self.notify("translated", (job.text, text))
            if self.cfg.sound:
                try:
                    winsound.Beep(1150, 75)
                except RuntimeError:
                    winsound.MessageBeep()
        else:
            self.notify("hint", "Буфер или окно изменились. Повторите копирование.")

    def close(self):
        self.closed = True
        self.switch(None)
