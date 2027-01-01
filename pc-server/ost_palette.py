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
    sat = min(.29, saturation * .44)

    def color(s, dark_tone, light_tone, shift=0):
        v = colorsys.hls_to_rgb((hue + shift) % 1, (light_tone if light else dark_tone)/100, s)
        return "#" + "".join(f"{round(c*255):02x}" for c in v)
    neutral = min(.105, sat * .55)
    return dict(BG=color(neutral, 13, 96), PANEL=color(neutral, 19, 91),
                FIELD=color(neutral, 25, 86), LINE=color(neutral, 31, 78),
                TEXT=color(neutral, 90, 21), DIM=color(neutral, 77, 32),
                LIME=color(sat*.85, 79, 29), SOFT=color(neutral, 27, 83),
                SIDE=color(neutral, 16, 94), SOURCE=color(sat*.60, 28, 82),
                TARGET=color(sat*.70, 30, 80, .035), PRIMARY=color(sat, 34, 74),
                ON_PRIMARY=color(neutral, 96, 13), HOVER=color(sat*.84, 35, 73),
                ERROR="#963d39" if light else "#edaaa4")
