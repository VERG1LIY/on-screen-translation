"""Capture actual preview screens on a disposable Android emulator."""
from pathlib import Path
import re
import subprocess as sp
import time
from xml.etree import ElementTree

package = "io.github.verg1liy.onscreentranslation.preview"


def adb(*args):
    return sp.check_output(["adb", *args], timeout=35)


def screen():
    for _ in range(5):
        try:
            adb("shell", "uiautomator", "dump", "/sdcard/ost.xml")
            root = ElementTree.fromstring(adb("exec-out", "cat", "/sdcard/ost.xml"))
            nodes = list(root.iter("node"))
            if any("Quickstep" in n.get("text", "") for n in nodes):
                tap(next(n for n in nodes if n.get("text") == "Close app"))
                time.sleep(2)
                continue
            if any(n.get("package") == package for n in nodes):
                return nodes
        except (sp.SubprocessError, ElementTree.ParseError):
            pass
        time.sleep(2)
    raise RuntimeError("Preview did not come to foreground")


def tap(node):
    x, y, x2, y2 = map(int, re.findall(r"\d+", node.get("bounds")))
    adb("shell", "input", "tap", str((x+x2)//2), str((y+y2)//2))


def capture(name, match):
    time.sleep(2)
    nodes = screen()
    if b"mInputShown=true" in adb("shell", "dumpsys", "input_method"):
        adb("shell", "input", "keyevent", "BACK")
        time.sleep(1)
        nodes = screen()
    items = [n for n in nodes if match in (n.get("text"), n.get("content-desc"))]
    if not items:
        raise RuntimeError([n.get("text") for n in nodes])
    Path("phone-" + name + ".png").write_bytes(adb("exec-out", "screencap", "-p"))
    return items[0]


for night, theme, title, second, check in (
        ("yes", "dark", "Модели", "models", "Настроить модели"),
        ("no", "light", "Плавающее окно", "options", "Непрозрачность фона · 86%")):
    adb("shell", "am", "force-stop", package)
    adb("shell", "cmd", "uimode", "night", night)
    adb("shell", "am", "start", "-W", "-n", package + "/io.github.verg1liy.onscreentranslation.MainActivity")
    tap(capture(theme, title))
    capture(second, check)
