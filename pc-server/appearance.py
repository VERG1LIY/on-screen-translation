import ctypes
import os


CANVAS = "#111622"
CARD = "#1a2232"
CONTROL = "#263144"
OUTLINE = "#3f4c61"
INK = "#f8faff"
MUTED = "#b7c5db"
ACCENT = "#c5f781"
ON_ACCENT = "#182a10"


def dark_title_bar(window):
    if os.name != "nt":
        return
    window.update_idletasks()
    get_parent = ctypes.windll.user32.GetParent
    get_parent.argtypes = [ctypes.c_void_p]
    get_parent.restype = ctypes.c_void_p
    hwnd = get_parent(window.winfo_id()) or window.winfo_id()
    enabled = ctypes.c_int(1)
    set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
    set_attribute.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    set_attribute(hwnd, 20, ctypes.byref(enabled), ctypes.sizeof(enabled))
