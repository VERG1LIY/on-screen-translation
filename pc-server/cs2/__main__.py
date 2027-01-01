import ctypes
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tkinter as tk
import winsound

from appearance import CANVAS, CARD, CONTROL, INK, MUTED, ACCENT, ON_ACCENT, dark_title_bar
from chat import Gate, Engine
import winclip as win


class App:
    def __init__(self, root, folder):
        self.root = root
        self.gate = Gate()
        self.engine = Engine(folder)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.sound = tk.BooleanVar(value=True)
        self.closed = False
        self.work = None
        self.rev = win.sequence()
        self.clip = win.Clipboard()
        root.title("OST  •  Чат CS2")
        root.configure(bg=CANVAS, padx=22, pady=20)
        root.resizable(False, False)
        dark_title_bar(root)
        root.protocol("WM_DELETE_WINDOW", self.close)

        def label(parent, text, size=10, color=INK, bold=False):
            widget = tk.Label(parent, text=text, anchor="w", justify="left", fg=color,
                              bg=parent["bg"], font=("Segoe UI", size, "bold" if bold else "normal"))
            widget.pack(fill="x", pady=2)
            return widget

        def button(parent, title, action):
            return tk.Button(parent, text=title, command=action, bg=ACCENT, fg=ON_ACCENT,
                             activebackground=INK, activeforeground=ON_ACCENT, relief="flat",
                             font=("Segoe UI", 10, "bold"), padx=15, pady=6, cursor="hand2")

        label(root, "ON-SCREEN TRANSLATION     /     CS2", 9, ACCENT, True)
        label(root, "Чат   RU → EN", 21, INK, True)
        label(root, "Локально   ·   HY-MT   ·   1 поток CPU   ·   Без звука игры", 10, MUTED)
        card = tk.Frame(root, bg=CARD, padx=16, pady=12)
        card.pack(fill="x", pady=14)
        self.status = label(card, "Загрузка модели…", 11, ACCENT, True)
        self.status.config(wraplength=430, width=48)
        label(card, "1    Выделите текст в чате CS2 и нажмите Ctrl+C.\n"
                    "2    Дождитесь сигнала о готовности перевода.\n"
                    "3    Нажмите Ctrl+V и проверьте текст перед Enter.", 10)
        label(root, "Если копирование в игре недоступно", 10, MUTED)
        row = tk.Frame(root, bg=CANVAS)
        row.pack(fill="x", pady=5)
        self.entry = tk.Entry(row, font=("Segoe UI", 12), width=29, fg=INK, bg=CONTROL,
                              relief="flat", insertbackground=INK)
        self.entry.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.send = button(row, "В буфер", self.submit)
        self.send.pack(side="right")
        self.preview = label(root, "", 10, MUTED)
        self.preview.config(wraplength=430, width=48)
        bar = tk.Frame(root, bg=CANVAS)
        bar.pack(fill="x", pady=(8, 0))
        tk.Checkbutton(bar, text="Сигнал готовности", variable=self.sound, fg=INK, bg=CANVAS,
                       activebackground=CANVAS, activeforeground=INK, selectcolor=CONTROL,
                       font=("Segoe UI", 10)).pack(side="left")
        self.toggle = button(bar, "Пауза", self.pause)
        self.toggle.pack(side="right")
        self.toggle.config(state="disabled")
        self.send.config(state="disabled")
        self.wait(self.pool.submit(self.engine.start), self.ready)
        self.root.after(200, self.check_revision)

    def wait(self, future, handler):
        if self.closed or future.cancelled():
            return
        if future.done():
            handler(future)
        else:
            self.root.after(70, self.wait, future, handler)

    def ready(self, future):
        error = future.exception()
        if error:
            self.engine.close()
            self.status.config(text=str(error) if isinstance(error, RuntimeError)
                               else "Ошибка загрузки. Проверьте файл HY-MT и llama.cpp.", fg="#ffad87")
            return
        self.toggle.config(state="normal")
        self.pause()

    def pause(self):
        self.cancel()
        self.rev = win.sequence()
        self.gate.reset(not self.gate.active)
        active = self.gate.active
        self.status.config(text="Готово  ·  Жду копирования из CS2" if active else "Пауза")
        self.toggle.config(text="Пауза" if active else "Включить")
        self.send.config(state="normal" if active else "disabled")
        self.preview.config(text="")

    def cancel(self):
        self.gate.latest = None
        if self.work:
            self.work.cancel()

    def check_revision(self):
        # Only read a DWORD when idle. Never re-enter Tk from a Win32 callback.
        if not self.closed:
            self.root.after(200, self.check_revision)
            if self.gate.active:
                self.changed(win.sequence())

    def changed(self, rev):
        if self.closed or not self.gate.active or rev == self.rev:
            return
        self.rev = rev
        had_job = self.gate.latest is not None
        self.cancel()
        self.capture(rev, had_job)

    def capture(self, rev, had_job=False, retry=0):
        if self.closed or not self.gate.active or rev != self.rev or rev != win.sequence():
            return
        if had_job:
            self.status.config(text="Буфер изменился  ·  Предыдущий перевод отменён")
        snap = win.snapshot()
        if snap.revision != rev:
            return
        try:
            job = self.gate.accept(snap, lambda: self.clip.read(snap))
        except BlockingIOError:
            if retry < 5:
                self.root.after(35, self.capture, rev, False, retry + 1)
            else:
                self.status.config(text="Буфер занят  ·  Скопируйте ещё раз")
            return
        if job:
            self.start(job)

    def submit(self):
        self.cancel()
        snap = win.snapshot()
        self.rev = snap.revision
        job = self.gate.manual(snap, self.entry.get())
        if job:
            self.start(job)
        else:
            self.status.config(text="Введите одну фразу на русском до 200 символов")

    def start(self, job):
        self.status.config(text="Перевожу…")
        self.work = self.pool.submit(self.engine.translate, job.text)
        self.wait(self.work, lambda future: self.finish(job, future))

    def finish(self, job, future, retry=0):
        if self.closed or job is not self.gate.latest:
            return
        try:
            text = future.result()
            done = self.clip.publish(self.gate, job, text)
        except BlockingIOError:
            if retry < 5:
                self.root.after(35, self.finish, job, future, retry + 1)
                return
            done = False
        except Exception:
            self.status.config(text="Ошибка перевода  ·  Повторите копирование")
            self.gate.latest = None
            return
        self.gate.latest = None
        if done:
            self.rev = win.sequence()
            self.status.config(text="Перевод в буфере  ·  Ctrl+V")
            if job.manual:
                self.preview.config(text=text)
            if self.sound.get():
                try:
                    winsound.Beep(1150, 75)
                except RuntimeError:
                    winsound.MessageBeep()
        else:
            self.status.config(text="Окно или буфер изменились  ·  Повторите копирование")

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.gate.reset()
        self.clip.close()
        self.engine.close()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def run():
    handle = win.mutex(None, False, r"Local\OST-CS2-Text-v1")
    if not handle or ctypes.get_last_error() == 183:
        ctypes.windll.user32.MessageBoxW(None, "Проверьте, не открыт ли уже переводчик.", "OST CS2", 64)
        return
    try:
        root = tk.Tk()
        folder = Path(sys.argv[0]).resolve().parent
        if folder.name.lower() == "cs2" and folder.parent.name.lower() == "pc-server":
            folder = folder.parent
        app = App(root, folder.parent)
        try:
            root.mainloop()
        finally:
            app.close()
    finally:
        win.close_handle(handle)


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, "Ошибка запуска — " + str(exc), "OST CS2", 16)

