from dataclasses import replace
from pathlib import Path
import os
import time
import math
import ctypes
import queue
import threading
import tkinter as tk
from tkinter import filedialog

import customtkinter as ui
from PIL import Image, ImageDraw, ImageTk
from logo import brand_image
from ost_session import Session
from ost_region import Region
import ost_palette

def set_palette(accent, light):
    ui.set_appearance_mode("light" if light else "dark")
    globals().update(ost_palette.tones(accent, light))


set_palette(*ost_palette.system())
MODE = {"chat": "Чат CS2", "voice": "Субтитры", "settings": "Настройки"}
PROFILE = {"quality": "Качество · 2,6 с", "fast": "Быстро · 2,0 с", "ultra": "Ультра · 1,5 с"}


def font(size=14, bold=False):
    return ui.CTkFont("Segoe UI", size, weight="bold" if bold else "normal")


def panel(parent, color="transparent", radius=0):
    return ui.CTkFrame(parent, fg_color=color, corner_radius=radius)


def label(parent, text="", color=None, size=14, bold=False, **kw):
    return ui.CTkLabel(parent, text=text, text_color=color or TEXT, font=font(size, bold),
                       anchor="w", justify="left", **kw)


def button(parent, text, cmd, primary=False, **kw):
    return ui.CTkButton(parent, text=text, command=cmd, height=42, corner_radius=23,
                        fg_color=PRIMARY if primary else FIELD,
                        hover_color=HOVER if primary else LINE,
                        text_color=ON_PRIMARY if primary else TEXT, font=font(14, True), **kw)


def entry(parent, variable=None, hint="", size=14):
    return ui.CTkEntry(parent, textvariable=variable, placeholder_text=hint, height=41,
                        border_width=1, corner_radius=17, fg_color=FIELD, border_color=LINE,
                        text_color=TEXT, font=font(size))


def lamp_image(state, light):
    # The outer halo follows the lamp. The centre also changes shape for colour blindness.
    colors = {"on": ("#69d6a0", "#17724a"), "off": ("#f18e8b", "#b44142"),
              "busy": ("#eac182", "#976219")}
    color = colors[state][int(light)]
    icon = Image.new("RGBA", (80, 80))
    draw = ImageDraw.Draw(icon)
    draw.ellipse((2, 2, 77, 77), fill=color+"28")
    if state == "busy":
        draw.arc((17, 17, 62, 62), -65, 212, fill=color, width=10)
    else:
        draw.ellipse((17, 17, 62, 62), fill=color)
        if state == "off":
            draw.rounded_rectangle((26, 36, 53, 43), radius=3, fill="#ffffff")
    return icon


class Interface:
    def __init__(self, store, check=False):
        self.palette = ost_palette.system()
        set_palette(*self.palette)
        self.store = store
        self.cfg = store.load()
        self.root = root = ui.CTk(fg_color=BG)
        root.title("OST   ·   On-screen Translation")
        small = check or root.winfo_screenheight() < 710 or root.winfo_screenwidth() < 940
        root.minsize(750, 488)
        root.geometry("762x490+3+2" if small else "900x610")
        if (store.bundle / "ost.ico").exists():
            root.after(300, lambda: root.iconbitmap(str(store.bundle / "ost.ico")))
        self.page = None
        self.motion = None
        enabled = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
        self.animate = bool(enabled.value)
        self.error = ""
        self.tray = None
        self.tray_ok = self.busy = self.closing = False
        self.events = queue.SimpleQueue()
        self.state = tk.StringVar(value="Подготовка…")
        self.result = tk.StringVar()
        self.invite_window = None
        self.invite_timer = None
        self.model = tk.StringVar(value=self.cfg.translation)
        self.speech = tk.StringVar(value=self.cfg.speech)
        self.sound = tk.BooleanVar(value=self.cfg.sound)
        self.ip = tk.StringVar(value=self.cfg.ip)
        self.backend = tk.StringVar(value=self.cfg.backend.upper())
        self.profile = tk.StringVar(value=PROFILE[self.cfg.profile])
        self.full = tk.BooleanVar()
        side = panel(root, SIDE)
        side.pack(side="left", fill="y")
        title = panel(side)
        title.pack(fill="x", padx=19, pady=(19, 18))
        self.logo = ui.CTkImage(brand_image(96), size=(42, 42))
        label(title, "   OST", TEXT, 25, True, image=self.logo, compound="left").pack(anchor="w")
        self.tabs = {}
        for name, icon in zip(MODE, ("\ue8bd", "\ue8b2", "\ue713")):
            item = ui.CTkButton(side, text="   "+MODE[name], anchor="w", width=166, height=48,
                                font=font(16, True), corner_radius=25, hover_color=SOFT,
                                command=lambda key=name: self.select(key))
            item.pack(padx=13, pady=3)
            glyph = ui.CTkLabel(item, text=icon, font=("Segoe MDL2 Assets", 17), width=26, bg_color=SIDE)
            # Use a reserved left gutter and forward icon clicks to the same action.
            item.configure(text="         "+MODE[name])
            glyph.place(x=11, rely=.5, anchor="w")
            glyph.bind("<Button-1>", lambda _, key=name: self.select(key))
            self.tabs[name] = (item, glyph)
        self.lamps = {}
        self.lamp_images = {state: ui.CTkImage(light_image=lamp_image(state, True),
                                               dark_image=lamp_image(state, False), size=(20, 20))
                            for state in ("on", "off", "busy")}
        for key, title in (("translation", "Перевод"), ("speech", "Распознавание")):
            lamp = ui.CTkButton(side, width=166, height=34, corner_radius=16,
                                anchor="w", border_spacing=10, text=title, font=font(14),
                                image=self.lamp_images["off"], fg_color=SIDE, hover_color=FIELD,
                                text_color=TEXT, text_color_disabled=DIM, state="disabled",
                                command=lambda k=key: self.stop_model(k))
            lamp.pack(padx=13, pady=(13 if key == "translation" else 0, 0))
            self.lamps[key] = lamp
        button(side, "Выход", self.exit, width=159).pack(side="bottom", padx=14, pady=(6, 12))
        self.tray_button = button(side, "В трей", self.hide, width=159, state="disabled")
        self.tray_button.pack(side="bottom")
        label(side, "Windows   /   0.8.1", DIM, 12).pack(side="bottom", pady=8)
        main = panel(root)
        main.pack(fill="both", expand=True, padx=20, pady=(12, 14))
        self.heading = label(main, "", size=33, bold=True)
        self.heading.pack(fill="x", pady=(1, 3))
        header = panel(main)
        header.pack(fill="x", pady=(0, 9))
        self.dot = label(header, "●", LIME, 17)
        self.dot.pack(side="left", padx=(0, 9))
        self.status = label(header, textvariable=self.state, size=15, bold=True, wraplength=345)
        self.power = button(header, "Остановить", self.power_click, width=116)
        self.power.pack(side="right")
        self.status.pack(side="left", fill="x", expand=True)
        self.stage = panel(main)
        self.stage.pack(fill="both", expand=True)
        self.pages = {k: panel(self.stage, PANEL if k != "chat" else BG, 28) for k in MODE}
        self.make_chat(self.pages["chat"])
        self.make_voice(self.pages["voice"])
        self.make_settings(self.pages["settings"])
        self.session = Session(root, store, self.notify)
        self.region = Region(self)
        root.protocol("WM_DELETE_WINDOW", self.hide)
        if not check:
            self.start_tray()
        self.poll()
        if not check:
            self.root.after(3000, self.watch_theme)
        self.select(self.cfg.mode if self.cfg.translation else "settings")
        if not self.cfg.translation:
            self.state.set("Выберите модель перевода")
            self.power.configure(text="Запустить")

    def watch_theme(self):
        if self.closing:
            return
        self.root.after(3000, self.watch_theme)
        if self.root.state() == "normal":
            self.recolor(ost_palette.system())

    def recolor(self, scheme):
        if scheme == self.palette:
            return
        old = ost_palette.tones(*self.palette)
        new = ost_palette.tones(*scheme)
        swap = {v: new[k] for k, v in old.items()}
        self.palette = scheme
        set_palette(*scheme)
        def walk(widget):
            if isinstance(widget, (ui.CTk, ui.CTkFrame, ui.CTkLabel, ui.CTkButton,
                                   ui.CTkEntry, ui.CTkCheckBox, ui.CTkOptionMenu, ui.CTkScrollableFrame)):
                for key in ("fg_color", "bg_color", "text_color", "hover_color", "border_color",
                            "text_color_disabled", "checkmark_color", "button_color", "button_hover_color", "placeholder_text_color"):
                    try:
                        value = widget.cget(key)
                        if isinstance(value, str) and value in swap:
                            widget.configure(**{key: swap[value]})
                    except (ValueError, KeyError, TypeError, AttributeError, tk.TclError):
                        pass
            for child in widget.winfo_children():
                walk(child)
        walk(self.root)
        # CTkScrollableFrame owns a native canvas outside the themed hierarchy.
        # Rebuild its controls on a palette change, preserving bound variables.
        self.form_host.destroy()
        self.footer.destroy()
        self.make_settings(self.pages["settings"])
        if self.busy:
            self.save_btn.configure(state="disabled")

    def make_chat(self, page):
        def chip(parent, name, color):
            ui.CTkLabel(parent, text=name, font=font(14, True), text_color=ON_PRIMARY,
                        fg_color=color, corner_radius=16, height=31, padx=16).pack(anchor="w", padx=23, pady=(18, 5))
        row = panel(page)
        row.pack(side="bottom", fill="x", pady=(15, 5))
        label(row, "Ctrl+C   →   сигнал   →   Ctrl+V", DIM, 15).pack(side="left", padx=12)
        self.send = button(row, "В буфер", self.submit, True, width=164, state="disabled")
        self.send.configure(height=53, corner_radius=28, font=font(17, True))
        self.send.pack(side="right")
        source = panel(page, PANEL, 30)
        source.pack(fill="both", expand=True, pady=(0, 4))
        chip(source, "Русский", SOURCE)
        self.source = entry(source, hint="Введите ответ или нажмите Ctrl+C в CS2", size=22)
        self.source.configure(height=50, border_width=0, fg_color=PANEL, corner_radius=0,
                              font=font(22, True), placeholder_text_color=DIM)
        self.source.pack(fill="both", expand=True, padx=23, pady=(2, 15))
        result = panel(page, PANEL, 30)
        result.pack(fill="both", expand=True, pady=(4, 0))
        chip(result, "Английский", TARGET)
        label(result, textvariable=self.result, size=23, bold=True, wraplength=448).pack(
            fill="both", expand=True, padx=26, pady=(3, 17))

    def make_voice(self, page):
        label(page, "Субтитры на ПК", size=23, bold=True).pack(fill="x", padx=25, pady=(12, 2))
        label(page, "Звук Windows   ·   Английский → Русский", DIM).pack(fill="x", padx=25)
        self.device = label(page, "", LIME)
        self.device.pack(fill="x", padx=25, pady=(8, 4))
        self.overlay = button(page, "Показать субтитры", lambda: self.session.command("toggle"),
                              True, state="disabled")
        self.overlay.pack(fill="x", padx=25, pady=(6, 14))
        label(page, "Подключение Android", size=17, bold=True).pack(fill="x", padx=25)
        label(page, "Задайте IPv4 в настройках. На телефоне откройте «Модели» → «ПК по Wi-Fi».", DIM,
              wraplength=420).pack(fill="x", padx=25, pady=(2, 6))
        self.copy = button(page, "Подключить телефон", self.invite, True, state="disabled")
        self.copy.pack(fill="x", padx=25, pady=8)

    def make_settings(self, page):
        self.footer = footer = panel(page)
        footer.pack(fill="x", side="bottom", padx=20, pady=12)
        self.form_host = panel(page, PANEL)
        self.form_host.pack(fill="both", expand=True, padx=12, pady=(10, 0))
        self.form = form = ui.CTkScrollableFrame(self.form_host, fg_color=PANEL, scrollbar_button_color=LINE)
        form.pack(fill="both", expand=True)
        for title, var, voice in (("Модель перевода · GGUF", self.model, False),
                                   ("Распознавание · папка faster-whisper", self.speech, True)):
            label(form, title, size=15, bold=True).pack(fill="x", padx=9, pady=(6, 3))
            row = panel(form)
            row.pack(fill="x", padx=8)
            button(row, "Выбрать", lambda v=var, s=voice: self.choose(v, s), width=86).pack(side="right")
            button(row, "Папка", lambda v=var: self.open_dir(v.get()), width=68).pack(side="right", padx=6)
            control = entry(row, var, size=13)
            control.pack(side="left", fill="x", expand=True)
            control.xview_moveto(0)
        label(form, "Для чата достаточно файла GGUF.", DIM, 13).pack(fill="x", padx=9)
        row = panel(form)
        row.pack(fill="x", padx=8, pady=(11, 6))
        for text, variable, values in (("Перевод субтитров", self.backend, ["CPU", "GPU"]),
                                       ("Длина фразы", self.profile, list(PROFILE.values()))):
            group = panel(row)
            group.pack(side="left", expand=True, fill="x", padx=(0, 8))
            label(group, text, DIM, 13).pack(fill="x")
            ui.CTkOptionMenu(group, variable=variable, values=values, height=35, font=font(),
                             fg_color=FIELD, text_color=TEXT, button_color=LINE, button_hover_color=SOFT).pack(fill="x")
        label(form, "IPv4 для Android · пустое поле оставляет только ПК", DIM, 13).pack(fill="x", padx=9)
        ip_row = panel(form)
        ip_row.pack(fill="x", padx=8, pady=(0, 9))
        button(ip_row, "Найти IPv4", self.find_ip, width=114).pack(side="right", padx=(6, 0))
        entry(ip_row, self.ip).pack(fill="x", expand=True)
        for title, var in (("Звуковой сигнал в чате CS2", self.sound),
                           ("Перепроверить SHA-256 при запуске субтитров", self.full)):
            ui.CTkCheckBox(form, text=title, variable=var, font=font(), fg_color=LIME,
                           checkmark_color=BG, hover_color=SOFT).pack(anchor="w", padx=10, pady=5)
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

    def enter_page(self, page):
        # A short damped spring, scheduled only while the page is in motion.
        started = time.monotonic()
        def step():
            t = (time.monotonic() - started) / .34 if self.animate else 1
            offset = 0 if t >= 1 else round(28 * math.exp(-5.6*t) * math.cos(5.3*t))
            page.place(x=0, y=offset, relwidth=1, relheight=1)
            self.motion = self.root.after(16, step) if t < 1 else None
        step()

    def select(self, name, restart=False):
        if self.busy or self.closing:
            return
        if self.page != name:
            if self.motion is not None:
                self.root.after_cancel(self.motion)
                self.motion = None
            if self.page:
                self.pages[self.page].place_forget()
            self.page = name
            self.heading.configure(text=MODE[name])
            self.enter_page(self.pages[name])
        for key, (item, icon) in self.tabs.items():
            active = key == name
            item.configure(fg_color=PRIMARY if active else SIDE, hover_color=HOVER if active else FIELD, text_color=ON_PRIMARY if active else TEXT)
            icon.configure(text_color=ON_PRIMARY if active else TEXT, fg_color=PRIMARY if active else SIDE, bg_color=PRIMARY if active else SIDE)
        if name == "settings":
            return
        if restart or self.cfg.mode != name or (self.session.cfg is None and not self.session.stopping):
            self.cfg = replace(self.cfg, mode=name)
            self.error = ""
            if self.cfg.blocked():
                # Merely navigating back from settings cannot undo a manual stop.
                self.session.switch(None)
                return
            self.session.switch(self.cfg, self.full.get())
            if name == "voice":
                self.full.set(False)

    def stop_model(self, key):
        session = self.session
        if (self.busy or self.closing or session.stopping or session.unloading
                or session.lights.get(key) != "on"):
            return
        self.cfg = replace(self.cfg, **{"hold_"+key: True})
        session.stop_model(key)
        try:
            self.store.save(self.cfg)
        except OSError:
            self.error = "Не удалось сохранить остановку модели"
            self.state.set(self.error)

    def power_click(self):
        if self.busy:
            return
        if self.session.cfg and not self.session.partial:
            self.session.switch(None)
        else:
            self.cfg = self.cfg.resume()
            self.select(self.cfg.mode, True)

    def submit(self):
        self.result.set("")
        self.session.submit(self.source.get())

    def find_ip(self):
        from ost_network import preferred_ip
        address = preferred_ip()
        if address:
            self.ip.set(address)
            self.state.set("Проверьте IPv4 и нажмите «Сохранить и применить»")
        else:
            self.state.set("Не удалось определить IPv4. Введите его вручную.")

    def invite(self):
        if not self.session.cfg or (not self.session.cfg.ip.strip() or self.session.cfg.ip.strip().startswith("127.")):
            self.select("settings")
            self.state.set("Укажите домашний IPv4 и нажмите «Сохранить и применить»")
            return
        self.dismiss_invite()
        self.session.command("invite")

    def dismiss_invite(self):
        if self.invite_timer:
            self.root.after_cancel(self.invite_timer)
            self.invite_timer = None
        if self.invite_window:
            self.invite_window.destroy()
            self.invite_window = None
            self.session.command("cancel_invite")

    def show_invite(self, code):
        import qrcode
        win = self.invite_window = tk.Toplevel(self.root)
        win.title("OST · Подключить телефон")
        win.configure(background=PANEL)
        win.transient(self.root)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.dismiss_invite)
        win.bind("<Escape>", lambda _: self.dismiss_invite())
        qr = qrcode.QRCode(box_size=6, border=4)
        qr.add_data(code)
        photo = ImageTk.PhotoImage(qr.make_image().convert("RGB"), master=win)
        tk.Label(win, text="Сканируйте в OST на телефоне", font=("Segoe UI", 13, "bold"),
                 bg=PANEL, fg=TEXT).pack(padx=18, pady=12)
        picture = tk.Label(win, image=photo, borderwidth=0)
        picture.image = photo
        picture.pack(padx=16)
        tk.Label(win, text="Одно подключение · 2 минуты · не делитесь кодом",
                 bg=PANEL, fg=TEXT).pack(pady=10)
        def copy_invite():
            self.root.clipboard_clear()
            self.root.clipboard_append(code)
            copy.configure(text="Скопировано")
        copy = button(win, "Копировать код", copy_invite)
        copy.pack(fill="x", padx=16, pady=(0, 14))
        win.grab_set()
        self.invite_timer = self.root.after(120000, self.dismiss_invite)

    def notify(self, kind, value):
        if kind == "screen":
            self.region.reply(value)
        elif kind == "lights":
            if value["translation"] != "on":
                self.region.close()
            for key, state in value.items():
                self.lamps[key].configure(image=self.lamp_images[state],
                                          state="normal" if state == "on" else "disabled")
        elif kind in ("stopping", "stopped", "error", "releasing", "partial"):
            self.send.configure(state="disabled")
            self.copy.configure(state="disabled")
            self.overlay.configure(state="disabled", text="Показать субтитры")
            self.power.configure(state="disabled" if kind in ("stopping", "releasing") else "normal", text="Запустить")
            self.device.configure(text="")
            self.dismiss_invite()
            self.dot.configure(text_color=DIM)
            if kind == "error":
                self.error = value
                self.dot.configure(text_color=ERROR)
            if kind == "partial":
                if self.session.lights["translation"] == "on":
                    self.copy.configure(state="normal")
                self.state.set("Субтитры на паузе")
                self.device.configure(text="Для работы нужны обе модели. Нажмите «Запустить».")
            else:
                self.state.set(self.error or ("Остановка…" if kind in ("stopping", "releasing") else "Остановлено"))
        elif kind == "loading":
            self.overlay.configure(state="disabled", text="Показать субтитры")
            self.dot.configure(text_color=DIM)
            self.power.configure(state="normal", text="Остановить")
            self.state.set("Загружаю модели…")
        elif kind == "ready":
            self.dot.configure(text_color=LIME)
            self.state.set("Готово")
            if self.session.gate.active:
                self.send.configure(state="normal")
            else:
                self.copy.configure(state="normal")
                self.device.configure(text=value + "   ·   Whisper на CPU")
                self.overlay.configure(state="normal")
        elif kind in ("hint", "status"):
            if not self.busy and (kind == "hint" or (self.session.ready and value.startswith("Готово"))):
                self.state.set(value)
        elif kind == "translated":
            source, text = value
            self.source.delete(0, "end")
            self.source.insert(0, source)
            self.result.set(text)
            self.state.set("Перевод в буфере")
        elif kind == "code":
            self.show_invite(value)
        elif kind == "paired":
            self.dismiss_invite()
            self.state.set("Телефон подключён")
        elif kind == "overlay":
            self.overlay.configure(text="Скрыть субтитры" if value else "Показать субтитры")

    def start_tray(self):
        import pystray
        events = self.events
        self.tray = pystray.Icon("OST", brand_image(64), "OST", pystray.Menu(
            pystray.MenuItem("Перевести область", lambda: events.put("screen"), default=True),
            pystray.MenuItem("Открыть", lambda: events.put("open")),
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
            if event == "screen":
                self.region.begin()
                continue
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
            self.region.close()
            if self.tray_ok:
                self.tray.stop()
            self.session.close()
