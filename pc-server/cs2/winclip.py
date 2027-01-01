"""Win32 events and clipboard ownership. Never reads or emits keyboard events."""
import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
from chat import Snapshot, result_ok

user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
PTR = c.c_void_p
UINT_PTR = c.c_size_t
LONG_PTR = c.c_ssize_t
PROC = c.WINFUNCTYPE(LONG_PTR, PTR, w.UINT, UINT_PTR, LONG_PTR)
WM_CLIPBOARDUPDATE = 0x031D
CF_UNICODETEXT = 13


def api(lib, name, result, *args):
    function = getattr(lib, name)
    function.argtypes = args
    function.restype = result
    return function


class Process(c.Structure):
    _fields_ = [("size", w.DWORD), ("uses", w.DWORD), ("pid", w.DWORD),
                ("heap", UINT_PTR), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD),
                ("name", w.WCHAR * 260)]


processes = api(kernel, "CreateToolhelp32Snapshot", PTR, w.DWORD, w.DWORD)
first = api(kernel, "Process32FirstW", w.BOOL, PTR, c.POINTER(Process))
next_process = api(kernel, "Process32NextW", w.BOOL, PTR, c.POINTER(Process))
close_handle = api(kernel, "CloseHandle", w.BOOL, PTR)
mutex = api(kernel, "CreateMutexW", PTR, PTR, w.BOOL, w.LPCWSTR)
foreground = api(user, "GetForegroundWindow", PTR)
owner = api(user, "GetClipboardOwner", PTR)
sequence = api(user, "GetClipboardSequenceNumber", w.DWORD)
window_pid = api(user, "GetWindowThreadProcessId", w.DWORD, PTR, w.LPDWORD)
create = api(user, "CreateWindowExW", PTR, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
             c.c_int, c.c_int, c.c_int, c.c_int, PTR, PTR, PTR, PTR)
destroy = api(user, "DestroyWindow", w.BOOL, PTR)
set_proc = api(user, "SetWindowLongPtrW", PTR, PTR, c.c_int, PTR)
forward = api(user, "CallWindowProcW", LONG_PTR, PTR, PTR, w.UINT, UINT_PTR, LONG_PTR)
listen = api(user, "AddClipboardFormatListener", w.BOOL, PTR)
unlisten = api(user, "RemoveClipboardFormatListener", w.BOOL, PTR)
open_clip = api(user, "OpenClipboard", w.BOOL, PTR)
close_clip = api(user, "CloseClipboard", w.BOOL)
empty = api(user, "EmptyClipboard", w.BOOL)
get_data = api(user, "GetClipboardData", PTR, w.UINT)
set_data = api(user, "SetClipboardData", PTR, w.UINT, PTR)
alloc = api(kernel, "GlobalAlloc", PTR, w.UINT, UINT_PTR)
size = api(kernel, "GlobalSize", UINT_PTR, PTR)
lock = api(kernel, "GlobalLock", PTR, PTR)
unlock = api(kernel, "GlobalUnlock", w.BOOL, PTR)
free = api(kernel, "GlobalFree", PTR, PTR)


def pid(hwnd):
    value = w.DWORD()
    if hwnd:
        window_pid(hwnd, c.byref(value))
    return value.value


def image_name(target):
    # Enumerate names only. No handle to the game or access to its memory.
    handle = processes(2, 0)
    if handle == PTR(-1).value:
        return ""
    try:
        row = Process()
        row.size = c.sizeof(row)
        found = first(handle, c.byref(row))
        while found:
            if row.pid == target:
                return row.name
            found = next_process(handle, c.byref(row))
        return ""
    finally:
        close_handle(handle)


def snapshot():
    rev = sequence()
    hwnd = foreground()
    target, source = pid(hwnd), pid(owner())
    image = image_name(target) if target and target == source else ""
    return Snapshot(rev, hwnd, target, source, image)


def block(text):
    data = text.encode("utf-16-le") + b"\0\0"
    handle = alloc(0x42, len(data))
    if not handle:
        raise MemoryError()
    ptr = lock(handle)
    if not ptr:
        free(handle)
        raise c.WinError(c.get_last_error())
    c.memmove(ptr, data, len(data))
    unlock(handle)
    return handle


class Clipboard:
    def __init__(self, changed):
        self.changed = changed
        self.window = create(0, "STATIC", "OST CS2", 0, 0, 0, 0, 0, None, None, None, None)
        if not self.window:
            raise c.WinError(c.get_last_error())
        self.callback = PROC(self.dispatch)
        self.old = set_proc(self.window, -4, c.cast(self.callback, PTR))
        if not self.old or not listen(self.window):
            self.close()
            raise OSError("Clipboard listener unavailable")

    def dispatch(self, hwnd, message, wp, lp):
        if message == WM_CLIPBOARDUPDATE:
            self.changed(sequence())
            return 0
        return forward(self.old, hwnd, message, wp, lp)

    @contextmanager
    def opened(self):
        if not open_clip(self.window):
            raise BlockingIOError()
        try:
            yield
        finally:
            close_clip()

    def read(self, snap):
        with self.opened():
            if sequence() != snap.revision or pid(owner()) != snap.pid or foreground() != snap.window:
                return None
            handle = get_data(CF_UNICODETEXT)
            if not handle or not 2 <= size(handle) <= 8192:
                return None
            ptr = lock(handle)
            if not ptr:
                raise BlockingIOError()
            try:
                raw = c.string_at(ptr, min(size(handle), 404))
                value, sep, _ = raw.decode("utf-16-le", "replace").partition("\0")
                return value if sep and "\ufffd" not in value else None
            finally:
                unlock(handle)

    def publish(self, gate, job, text):
        if not result_ok(text):
            return False
        with self.opened():
            if not gate.current(job, snapshot()):
                return False
            output = block(text)
            backup = None
            try:
                if not job.manual:
                    backup = block(job.text)
                if sequence() != job.snapshot.revision or foreground() != job.snapshot.window:
                    return False
                if not empty():
                    raise OSError("EmptyClipboard")
                if not set_data(CF_UNICODETEXT, output):
                    if backup and set_data(CF_UNICODETEXT, backup):
                        backup = None
                    raise OSError("SetClipboardData")
                output = None  # Ownership has passed to Windows.
                return True
            finally:
                if output:
                    free(output)
                if backup:
                    free(backup)

    def close(self):
        if self.window:
            unlisten(self.window)
            if self.old:
                set_proc(self.window, -4, self.old)
            destroy(self.window)
            self.window = None

