from dataclasses import replace
from pathlib import Path
import os
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ui
from logo import brand_image
from ost_session import Session

BG, PANEL, FIELD, LINE = "#10151e", "#19212e", "#242f40", "#344155"
TEXT, DIM, LIME, SOFT = "#f3f6fb", "#a9b8cb", "#b4f953", "#354728"
MODE = {"chat": "Чат CS2", "voice": "Субтитры", "settings": "Настройки"}
PROFILE = {"quality": "Качество · 2,6 с", "fast": "Быстро · 2,0 с", "ultra": "Ультра · 1,5 с"}


def font(size=14, bold=False):
    return ui.CTkFont("Segoe UI", size, weight="bold" if bold else "normal")


def panel(parent, color="transparent", radius=0):
    return ui.CTkFrame(parent, fg_color=color, corner_radius=radius)


def label(parent, text="", color=TEXT, size=14, bold=False, **kw):
    return ui.CTkLabel(parent, text=text, text_color=color, font=font(size, bold),
                       anchor="w", justify="left", **kw)


def button(parent, text, cmd, primary=False, **kw):
    return ui.CTkButton(parent, text=text, command=cmd, height=39, corner_radius=10,
                        fg_color=LIME if primary else FIELD,
                        hover_color="#ccff82" if primary else LINE,
                        text_color=BG if primary else TEXT, font=font(14, True), **kw)


def entry(parent, variable=None, hint="", size=14):
    return ui.CTkEntry(parent, textvariable=variable, placeholder_text=hint, height=41,
                        border_width=1, corner_radius=9, fg_color=FIELD, border_color=LINE,
                        text_color=TEXT, font=font(size))


class Interface:
    def __init__(self, store, check=False):
        ui.set_appearance_mode("dark")
        self.store = store
        self.cfg = store.load()
        self.root = root = ui.CTk(fg_color=BG)
        root.title("OST   ·   On-screen Translation")
        root.geometry("900x550")
        root.minsize(810, 510)
        if (store.bundle / "ost.ico").exists():
            root.after(300, lambda: root.iconbitmap(str(store.bundle / "ost.ico")))
        self.page = None
        self.error = ""
        self.tray = None
        self.tray_ok = self.busy = self.closing = False
        self.events = queue.SimpleQueue()
        self.state = tk.StringVar(value="Подготовка…")
        self.result = tk.StringVar()
        self.code = tk.StringVar()
        self.model = tk.StringVar(value=self.cfg.translation)
        self.speech = tk.StringVar(value=self.cfg.speech)
        self.sound = tk.BooleanVar(value=self.cfg.sound)
        self.ip = tk.StringVar(value=self.cfg.ip)
        self.backend = tk.StringVar(value=self.cfg.backend.upper())
        self.profile = tk.StringVar(value=PROFILE[self.cfg.profile])
        self.full = tk.BooleanVar()
        side = panel(root, "#141b26")
        side.pack(side="left", fill="y")
        title = panel(side)
        title.pack(fill="x", padx=19, pady=(22, 32))
        self.logo = ui.CTkImage(brand_image(96), size=(42, 42))
        label(title, "   OST", TEXT, 25, True, image=self.logo, compound="left").pack(anchor="w")
        self.tabs = {}
        for name, icon in zip(MODE, ("\ue8bd", "\ue8b2", "\ue713")):
            item = ui.CTkButton(side, text="   "+MODE[name], anchor="w", width=166, height=48,
                                font=font(16, True), corner_radius=10, hover_color=FIELD,
                                command=lambda key=name: self.select(key))
            item.pack(padx=13, pady=3)
            glyph = ui.CTkLabel(item, text=icon, font=("Segoe MDL2 Assets", 17), width=23)
            # Use a reserved left gutter and forward icon clicks to the same action.
            item.configure(text="         "+MODE[name])
            glyph.place(x=11, rely=.5, anchor="w")
            glyph.bind("<Button-1>", lambda _, key=name: self.select(key))
            self.tabs[name] = (item, glyph)
        button(side, "Выход", self.exit, width=159).pack(side="bottom", padx=14, pady=(8, 18))
        self.tray_button = button(side, "В трей", self.hide, width=159, state="disabled")
        self.tray_button.pack(side="bottom")
        label(side, "Windows   /   0.7.0", DIM, 12).pack(side="bottom", pady=8)
        main = panel(root)
        main.pack(fill="both", expand=True, padx=25, pady=(20, 21))
        header = panel(main)
        header.pack(fill="x", pady=(0, 15))
        self.dot = label(header, "●", LIME, 17)
        self.dot.pack(side="left", padx=(0, 9))
        self.status = label(header, textvariable=self.state, size=15, bold=True, wraplength=460)
        self.status.pack(side="left", fill="x", expand=True)
        self.power = button(header, "Остановить", self.power_click, width=116)
        self.power.pack(side="right")
        self.pages = {k: panel(main, PANEL, 16) for k in MODE}
        self.make_chat(self.pages["chat"])
        self.make_voice(self.pages["voice"])
        self.make_settings(self.pages["settings"])
        self.session = Session(root, store, self.notify)
        root.protocol("WM_DELETE_WINDOW", self.hide)
        if not check:
            self.start_tray()
        self.poll()
        self.select(self.cfg.mode if self.cfg.translation else "settings")
        if not self.cfg.translation:
            self.state.set("Выберите модель перевода")
            self.power.configure(text="Запустить")

    def make_chat(self, page):
        top = panel(page)
        top.pack(fill="x", padx=24, pady=(21, 12))
        label(top, "Русский    →    Английский", TEXT, 17, True).pack(side="left")
        label(top, "CPU  ·  1 поток", DIM, 13).pack(side="right")
        self.source = entry(page, hint="Введите ответ или скопируйте фразу в CS2", size=19)
        self.source.configure(height=64)
        self.source.pack(fill="x", padx=23, pady=(6, 14))
        line = panel(page, LINE)
        line.configure(height=1)
        line.pack(fill="x", padx=25, pady=(6, 12))
        label(page, "Перевод", DIM, 13).pack(fill="x", padx=26)
        label(page, textvariable=self.result, size=21, bold=True, wraplength=514).pack(
            fill="both", expand=True, padx=26, pady=(0, 10))
        row = panel(page)
        row.pack(side="bottom", fill="x", padx=23, pady=(12, 21))
        label(row, "Ctrl+C   →   сигнал   →   Ctrl+V", DIM, 14).pack(side="left")
        self.send = button(row, "В буфер", self.submit, True, width=143, state="disabled")
        self.send.pack(side="right")

    def make_voice(self, page):
        label(page, "Субтитры на ПК", size=23, bold=True).pack(fill="x", padx=25, pady=(22, 3))
        label(page, "Звук Windows   ·   Английский → Русский", DIM).pack(fill="x", padx=25)
        self.device = label(page, "", LIME)
        self.device.pack(fill="x", padx=25, pady=(8, 4))
        self.overlay = button(page, "Показать субтитры", lambda: self.session.command("toggle"),
                              True, state="disabled")
        self.overlay.pack(fill="x", padx=25, pady=(10, 23))
        label(page, "Подключение Android", size=17, bold=True).pack(fill="x", padx=25)
        label(page, "Укажите IPv4 в настройках для перевода по Wi-Fi.", DIM,
              wraplength=480).pack(fill="x", padx=25, pady=(2, 6))
        row = panel(page)
        row.pack(fill="x", padx=25, pady=8)
        self.copy = button(row, "Копировать", self.copy_code, width=120, state="disabled")
        self.copy.pack(side="right", padx=(9, 0))
        field = entry(row, self.code)
        field.configure(state="readonly")
        field.pack(fill="x", expand=True, side="left")

    def make_settings(self, page):
        form = ui.CTkScrollableFrame(page, fg_color=PANEL, scrollbar_button_color=LINE)
        form.pack(fill="both", expand=True, padx=12, pady=(10, 0))
        for title, var, voice in (("Модель перевода · GGUF", self.model, False),
                                   ("Распознавание · папка faster-whisper", self.speech, True)):
            label(form, title, size=15, bold=True).pack(fill="x", padx=9, pady=(6, 3))
            row = panel(form)
            row.pack(fill="x", padx=8)
            button(row, "Выбрать", lambda v=var, s=voice: self.choose(v, s), width=86).pack(side="right")
            button(row, "Папка", lambda v=var: self.open_dir(v.get()), width=68).pack(side="right", padx=6)
            control = entry(row, var, size=13)
            control.pack(side="left", fill="x", expand=True)
            control.xview_moveto(1)
        label(form, "Полный путь виден в поле. Для чата достаточно GGUF.", DIM, 13).pack(fill="x", padx=9)
        row = panel(form)
        row.pack(fill="x", padx=8, pady=(11, 6))
        for text, variable, values in (("Перевод субтитров", self.backend, ["CPU", "GPU"]),
                                       ("Длина фразы", self.profile, list(PROFILE.values()))):
            group = panel(row)
            group.pack(side="left", expand=True, fill="x", padx=(0, 8))
            label(group, text, DIM, 13).pack(fill="x")
            ui.CTkOptionMenu(group, variable=variable, values=values, height=35, font=font(),
                             fg_color=FIELD, button_color=LINE, button_hover_color=SOFT).pack(fill="x")
        label(form, "IPv4 для Android · пустое поле оставляет только ПК", DIM, 13).pack(fill="x", padx=9)
        entry(form, self.ip).pack(fill="x", padx=8, pady=(0, 9))
        for title, var in (("Звуковой сигнал в чате CS2", self.sound),
                           ("Перепроверить SHA-256 при запуске субтитров", self.full)):
            ui.CTkCheckBox(form, text=title, variable=var, font=font(), fg_color=LIME,
                           checkmark_color=BG, hover_color=SOFT).pack(anchor="w", padx=10, pady=5)
        footer = panel(page)
        footer.pack(fill="x", side="bottom", padx=20, pady=12)
        button(footer, "Найти модели", self.find_models, width=134).pack(side="left")
        self.save_btn = button(footer, "Сохранить и применить", self.apply, True, width=194)
        self.save_btn.pack(side="right")

    def choose(self, var, speech):
        path = (filedialog.askdirectory(parent=self.root, title="Папка с model.bin") if speech else
                filedialog.askopenfilename(parent=self.root, filetypes=[("GGUF", "*.gguf")]))
        if path:
            var.set(str(Path(path)))

    def open_dir(self, value):
        path = Path(value)
        if value and path.exists():
            os.startfile(str(path if path.is_dir() else path.parent))
        else:
            self.state.set("Путь не найден. Выберите модель.")

    def find_models(self):
        found = self.store.defaults()
        if found.translation:
            self.model.set(found.translation)
        if found.speech:
            self.speech.set(found.speech)
        self.state.set("Найдено моделей: " + str(int(bool(found.translation)) + int(bool(found.speech))))

    def apply(self):
        if self.busy:
            return
        self.busy = True
        self.save_btn.configure(state="disabled")
        self.state.set("Проверяю файлы…")
        cfg = replace(self.cfg, ip=self.ip.get().strip(), backend=self.backend.get().lower(),
                      profile=next(k for k, v in PROFILE.items() if v == self.profile.get()), sound=self.sound.get())
        self.session.wait(self.session.pool.submit(cfg.update_models, self.model.get(), self.speech.get()),
                          self.saved)

    def saved(self, future):
        self.busy = False
        self.save_btn.configure(state="normal")
        try:
            self.cfg = future.result()
            self.store.save(self.cfg)
        except (OSError, ValueError) as err:
            self.state.set(str(err))
            return
        self.select(self.cfg.mode, True)

    def select(self, name, restart=False):
        if self.busy or self.closing:
            return
        if self.page:
            self.pages[self.page].pack_forget()
        self.page = name
        self.pages[name].pack(fill="both", expand=True)
        for key, (item, icon) in self.tabs.items():
            active = key == name
            item.configure(fg_color=SOFT if active else "transparent", text_color=LIME if active else TEXT)
            icon.configure(text_color=LIME if active else TEXT, fg_color=SOFT if active else "#141b26")
        if name == "settings":
            return
        if restart or self.cfg.mode != name or (self.session.cfg is None and not self.session.stopping):
            self.cfg = replace(self.cfg, mode=name)
            self.error = ""
            self.session.switch(self.cfg, self.full.get())
            if name == "voice":
                self.full.set(False)

    def power_click(self):
        if self.busy:
            return
        if self.session.cfg:
            self.session.switch(None)
        else:
            self.select(self.cfg.mode, True)

    def submit(self):
        self.result.set("")
        self.session.submit(self.source.get())

    def copy_code(self):
        if self.code.get():
            self.root.clipboard_clear()
            self.root.clipboard_append(self.code.get())
            self.state.set("Код скопирован")

    def notify(self, kind, value):
        if kind in ("stopping", "stopped", "error"):
            self.send.configure(state="disabled")
            self.copy.configure(state="disabled")
            self.overlay.configure(state="disabled", text="Показать субтитры")
            self.power.configure(state="disabled" if kind == "stopping" else "normal", text="Запустить")
            self.device.configure(text="")
            self.code.set("")
            self.dot.configure(text_color=DIM)
            if kind == "error":
                self.error = value
                self.dot.configure(text_color="#ffa081")
            self.state.set(self.error or ("Остановка…" if kind == "stopping" else "Остановлено"))
        elif kind == "loading":
            self.power.configure(state="normal", text="Остановить")
            self.state.set("Загружаю модели…")
        elif kind == "ready":
            self.dot.configure(text_color=LIME)
            self.state.set("Готово")
            if self.session.gate.active:
                self.send.configure(state="normal")
            else:
                self.device.configure(text=value + "   ·   Whisper на CPU")
                self.overlay.configure(state="normal")
        elif kind in ("hint", "status"):
            if not self.busy and (kind == "hint" or value.startswith("Готово")):
                self.state.set(value)
        elif kind == "translated":
            source, text = value
            self.source.delete(0, "end")
            self.source.insert(0, source)
            self.result.set(text)
            self.state.set("Перевод в буфере")
        elif kind == "code":
            self.code.set(value)
            self.copy.configure(state="normal")
        elif kind == "overlay":
            self.overlay.configure(text="Скрыть субтитры" if value else "Показать субтитры")

    def start_tray(self):
        import pystray
        events = self.events
        self.tray = pystray.Icon("OST", brand_image(64), "OST", pystray.Menu(
            pystray.MenuItem("Открыть", lambda: events.put("open"), default=True),
            pystray.MenuItem("Чат CS2", lambda: events.put("chat")),
            pystray.MenuItem("Субтитры", lambda: events.put("voice")),
            pystray.MenuItem("Выход", lambda: events.put("exit"))))

        def setup(icon):
            icon.visible = True
            events.put("tray")

        def run():
            try:
                self.tray.run(setup)
            finally:
                events.put("lost")
        threading.Thread(target=run, daemon=True).start()

    def poll(self):
        while not self.events.empty():
            event = self.events.get()
            if event == "exit":
                self.exit()
                return
            if event == "tray":
                self.tray_ok = True
                self.tray_button.configure(state="normal")
            else:
                if event == "lost":
                    self.tray_ok = False
                    self.tray_button.configure(state="disabled")
                self.root.deiconify()
                self.root.lift()
                if event in MODE:
                    self.select(event)
        if not self.closing:
            self.root.after(220, self.poll)

    def hide(self):
        if self.tray_ok:
            self.root.withdraw()
        else:
            self.exit()

    def exit(self):
        if not self.closing:
            self.closing = True
            if self.tray_ok:
                self.tray.stop()
            self.session.close()
