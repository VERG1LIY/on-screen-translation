import logging
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk

from appearance import ACCENT, CANVAS, CARD, CONTROL, INK, MUTED, ON_ACCENT, OUTLINE, dark_title_bar
from desktop import DesktopOverlay
from logo import brand_image
from performance import save_preferences


LOGGER = logging.getLogger(__name__)


def start_tray(events):
    import pystray
    icon = pystray.Icon(
        "on-screen-translation", brand_image(64), "Перевод поверх видео",
        menu=pystray.Menu(
            pystray.MenuItem("Открыть окно", lambda: events.put(("restore", None)), default=True),
            pystray.MenuItem("Перевод на этом ПК", lambda: events.put(("desktop", None))),
            pystray.MenuItem("Выход", lambda: events.put(("exit", None))),
        ),
    )

    def setup(ready_icon):
        try:
            ready_icon.visible = True
            events.put(("tray", True))
        except Exception:
            LOGGER.exception("Could not display the Windows tray icon")
            ready_icon.stop()

    def run():
        try:
            icon.run(setup)
        except Exception:
            LOGGER.exception("Windows tray stopped unexpectedly")
        finally:
            events.put(("tray", False))

    threading.Thread(target=run, name="windows-tray", daemon=True).start()
    return icon


def show(args, serve, preferred_ip, translation_pieces, ready_file=None):
    from PIL import ImageTk

    root = tk.Tk()
    root.withdraw()
    root.title("Перевод поверх видео")
    root.configure(background=CANVAS)
    root.geometry("680x680")
    root.minsize(568, 520)
    window_icon = ImageTk.PhotoImage(brand_image(64), master=root)
    root.iconphoto(True, window_icon)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Accent.TButton", background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                    padding=(16, 11), font=("Segoe UI Semibold", 11), relief="flat")
    style.map("Accent.TButton", background=[("disabled", CONTROL), ("active", "#d4ffa0")],
              foreground=[("disabled", MUTED)])
    style.configure("Panel.TButton", background=CONTROL, foreground=INK, bordercolor=OUTLINE,
                    padding=(13, 9), font=("Segoe UI", 10), relief="flat")
    style.map("Panel.TButton", background=[("active", OUTLINE)], foreground=[("disabled", "#8393aa")])
    style.configure("Panel.TEntry", fieldbackground=CANVAS, background=CANVAS, foreground=INK,
                    insertcolor=INK, bordercolor=OUTLINE, padding=(10, 8))
    style.map("Panel.TEntry", fieldbackground=[("readonly", CANVAS), ("disabled", CANVAS)],
              foreground=[("disabled", MUTED)])
    style.configure("Accent.Horizontal.TProgressbar", background=ACCENT, troughcolor=CONTROL,
                    lightcolor=ACCENT, darkcolor=ACCENT, bordercolor=CARD, thickness=5)

    address = tk.StringVar(value=preferred_ip())
    state = tk.StringVar(value="Сервер остановлен")
    code = tk.StringVar()
    backend = tk.StringVar(value=args.backend)
    profile = tk.StringVar(value=args.profile)
    verify = tk.BooleanVar(value=args.force_verify)
    phase = tk.StringVar(value="Остановлен")
    updates = queue.SimpleQueue()
    stop = threading.Event()
    thread = None
    closing = False
    tray_ready = False
    models = None
    desktop = None

    def label(parent, text="", color=INK, size=11, medium=False, **kwargs):
        return tk.Label(parent, text=text, foreground=color, background=parent["background"],
                        font=("Segoe UI Semibold" if medium else "Segoe UI", size),
                        anchor="w", justify="left", **kwargs)

    body = tk.Frame(root, background=CANVAS)
    body.pack(fill="both", expand=True, padx=24, pady=18)
    header = tk.Frame(body, background=CANVAS)
    header.pack(fill="x", pady=(0, 13))
    logo = ImageTk.PhotoImage(brand_image(54), master=root)
    tk.Label(header, image=logo, background=CANVAS, borderwidth=0).pack(side="left", padx=(0, 12))
    title = tk.Frame(header, background=CANVAS)
    title.pack(side="left", fill="x", expand=True)
    label(title, "Перевод поверх видео", size=22, medium=True).pack(fill="x")
    label(title, "Английская речь → русские субтитры", color=MUTED).pack(fill="x", pady=(1, 0))

    status_card = tk.Frame(body, background=CARD, highlightbackground=OUTLINE, highlightthickness=1,
                           padx=15, pady=10)
    status_card.pack(fill="x")
    label(status_card, "Сервер и модели", size=14, medium=True).pack(fill="x")
    label(status_card, color=ACCENT, medium=True, textvariable=phase).pack(fill="x", pady=(4, 0))
    label(status_card, color=MUTED, textvariable=state, wraplength=505).pack(fill="x", pady=(1, 4))
    progress = ttk.Progressbar(status_card, mode="indeterminate", style="Accent.Horizontal.TProgressbar")
    progress.pack(fill="x")

    connections = tk.Frame(body, background=CARD, highlightbackground=OUTLINE, highlightthickness=1,
                           padx=15, pady=10)
    connections.pack(fill="x", pady=(11, 0))
    label(connections, "Подключение по Wi-Fi", size=14, medium=True).pack(fill="x")
    label(connections, "IP компьютера · пустое поле — только этот ПК", color=MUTED, size=10
          ).pack(fill="x", pady=(4, 3))
    entry = ttk.Entry(connections, textvariable=address, style="Panel.TEntry")
    entry.pack(fill="x")
    label(connections, "Код подключения для Android", color=MUTED, size=10).pack(fill="x", pady=(6, 3))
    code_row = tk.Frame(connections, background=CARD)
    code_row.pack(fill="x")
    ttk.Entry(code_row, textvariable=code, state="readonly", style="Panel.TEntry").pack(
        side="left", fill="x", expand=True,
    )

    def copy():
        if code.get():
            root.clipboard_clear()
            root.clipboard_append(code.get())
            copy_button.configure(text="Скопировано")
            root.after(1600, lambda: copy_button.configure(text="Копировать"))

    copy_button = ttk.Button(code_row, text="Копировать", command=copy, style="Panel.TButton", state="disabled")
    copy_button.pack(side="right", padx=(8, 0))

    controls = tk.Frame(body, background=CARD, padx=15, pady=10)
    controls.pack(fill="x", pady=(11, 0))
    label(controls, "Translation engine (Whisper: CPU)", size=11, medium=True).pack(anchor="w")
    engine_select = ttk.Combobox(controls, textvariable=backend, values=("cpu", "gpu"), state="readonly")
    engine_select.pack(fill="x", pady=(3, 5))
    label(controls, "Subtitle mode: quality 2.6s / fast 2.0s / ultra 1.5s", size=10).pack(anchor="w")
    profile_select = ttk.Combobox(controls, textvariable=profile, values=("quality", "fast", "ultra"), state="readonly")
    profile_select.pack(fill="x", pady=(3, 0))
    verify_check = ttk.Checkbutton(controls, text="Full SHA-256 check at next start", variable=verify)
    verify_check.pack(anchor="w")
    engine_label = label(controls, "", color=MUTED, size=10)
    engine_label.pack(anchor="w")

    def status(value):
        updates.put(("status", value))

    def run(ip):
        try:
            serve(args, ip, stop, status, lambda value: updates.put(("code", value)),
                  lambda value: updates.put(("ready", value)))
        except InterruptedError:
            pass
        except Exception as error:
            LOGGER.exception("Could not start the server")
            updates.put(("error", str(error)))
        finally:
            updates.put(("finished", None))

    def start():
        nonlocal thread
        code.set("")
        stop.clear()
        args.backend, args.profile, args.force_verify = backend.get(), profile.get(), verify.get()
        save_preferences(args.runtime, args.backend, args.profile)
        verify.set(False)
        engine_select.configure(state="disabled")
        profile_select.configure(state="disabled")
        verify_check.configure(state="disabled")
        entry.configure(state="disabled")
        start_button.configure(state="disabled")
        stop_button.configure(state="normal")
        phase.set("Загрузка")
        state.set("Подготовка сервера…")
        progress.start(15)
        thread = threading.Thread(target=run, args=(address.get().strip() or "127.0.0.1",))
        thread.start()

    def desktop_closed():
        nonlocal desktop
        desktop = None
        desktop_button.configure(text="Перевод на этом ПК")

    def toggle_desktop():
        nonlocal desktop
        if desktop is not None:
            desktop.close()
        elif models is not None and not stop.is_set():
            desktop = DesktopOverlay(root, models, translation_pieces, desktop_closed)
            desktop_button.configure(text="Закрыть субтитры на ПК")

    def halt():
        if desktop is not None:
            desktop.close()
        desktop_button.configure(state="disabled")
        stop.set()
        stop_button.configure(state="disabled")
        phase.set("Остановка")
        state.set("Остановка сервера…")

    def exit_app():
        nonlocal closing
        closing = True
        halt()
        if tray is not None:
            tray.stop()

    def hide():
        if tray_ready and not closing:
            root.withdraw()

    def restore():
        if not closing:
            root.deiconify()
            root.lift()
            root.focus_force()

    def close_window():
        if tray_ready:
            hide()
        else:
            exit_app()

    def minimized(event):
        if event.widget is root and root.state() == "iconic":
            root.after_idle(hide)

    def refresh():
        nonlocal models, tray_ready
        while not updates.empty():
            kind, value = updates.get_nowait()
            if kind == "status":
                state.set(value)
            elif kind == "code":
                code.set(value)
                copy_button.configure(state="normal")
            elif kind == "ready":
                models = value
                engine_label.configure(text=f"Active: {models.backend_detail}; Whisper: CPU")
                progress.stop()
                if not stop.is_set():
                    phase.set("Готово")
                    desktop_button.configure(state="normal")
            elif kind == "error":
                phase.set("Ошибка")
                state.set(value)
            elif kind == "finished":
                models = None
                engine_select.configure(state="readonly")
                profile_select.configure(state="readonly")
                verify_check.configure(state="normal")
                if desktop is not None:
                    desktop.close()
                progress.stop()
                desktop_button.configure(state="disabled")
                code.set("")
                copy_button.configure(state="disabled")
                entry.configure(state="normal")
                start_button.configure(state="normal")
                stop_button.configure(state="disabled")
                if stop.is_set():
                    phase.set("Остановлен")
                    state.set("Сервер остановлен")
            elif kind == "tray":
                tray_ready = value
                tray_button.configure(state="normal" if value else "disabled")
                if not value and root.state() == "withdrawn":
                    restore()
            elif kind == "restore":
                restore()
            elif kind == "desktop":
                toggle_desktop()
            elif kind == "exit":
                exit_app()
        if models is not None:
            engine_label.configure(text=f"Active: {models.backend_detail}; Whisper: CPU")
        if closing and (thread is None or not thread.is_alive()):
            root.destroy()
        else:
            root.after(50, refresh)

    desktop_button = ttk.Button(body, text="Перевод на этом ПК", command=toggle_desktop,
                                style="Accent.TButton", state="disabled")
    desktop_button.pack(fill="x", pady=(12, 0))
    footer = tk.Frame(body, background=CANVAS)
    footer.pack(fill="x", pady=(9, 0))
    start_button = ttk.Button(footer, text="Запустить", command=start, style="Panel.TButton")
    start_button.pack(side="left")
    stop_button = ttk.Button(footer, text="Остановить", command=halt, style="Panel.TButton", state="disabled")
    stop_button.pack(side="left", padx=8)
    tray_button = ttk.Button(footer, text="В трей", command=hide, style="Panel.TButton", state="disabled")
    tray_button.pack(side="right")
    ttk.Button(footer, text="Выход", command=exit_app, style="Panel.TButton").pack(side="right", padx=8)

    try:
        tray = start_tray(updates)
    except Exception:
        LOGGER.exception("Could not initialize the Windows tray")
        tray = None
    root.bind("<Unmap>", minimized)
    root.protocol("WM_DELETE_WINDOW", close_window)
    root.update_idletasks()
    root.minsize(568, max(520, root.winfo_reqheight()))
    root.deiconify()
    dark_title_bar(root)
    refresh()
    start()
    if ready_file is not None:
        ready_file.write_text(str(os.getpid()), encoding="ascii")
    root.mainloop()
