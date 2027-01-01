"""Tonal surfaces and accessible foregrounds derived from the Windows accent."""
import colorsys


def rgb(text):
    return tuple(int(text[i:i+2], 16)/255 for i in (1, 3, 5))


def system():
    import winreg
    def read(key, name, fallback):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                return winreg.QueryValueEx(handle, name)[0]
        except OSError:
            return fallback
    light = read(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 0)
    value = read(r"Software\Microsoft\Windows\DWM", "AccentColor", 0xff83c450)
    if not isinstance(value, int):
        value = 0xff83c450
    accent = "#" + "".join(f"{(value >> shift) & 255:02x}" for shift in (0, 8, 16))
    return accent, bool(light)


def tones(accent, light):
    hue, _, saturation = colorsys.rgb_to_hls(*rgb(accent))
    sat = min(.78, max(.42, saturation))
    if saturation < .08:
        hue, sat = .43, .22

    def color(s, dark_tone, light_tone, shift=0):
        v = colorsys.hls_to_rgb((hue + shift) % 1, (light_tone if light else dark_tone)/100, s)
        return "#" + "".join(f"{round(c*255):02x}" for c in v)
    return dict(BG=color(.18, 8, 97), PANEL=color(.16, 16, 92), FIELD=color(.15, 22, 86),
                LINE=color(.15, 32, 75), TEXT=color(.15, 96, 10), DIM=color(.12, 78, 30),
                LIME=color(sat, 79, 24), SOFT=color(.18, 30, 78), SIDE=color(.17, 12, 94),
                SOURCE=color(.38, 74, 26), TARGET=color(.54, 84, 28, .31),
                HOVER=color(.58, 86, 20), ERROR="#a42715" if light else "#ffb5a0")
