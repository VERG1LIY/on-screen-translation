"""Windows playback capture and local, streaming captions."""

from collections import deque
import logging
import queue
import threading
import time
import tkinter as tk

import av
import numpy as np

from performance import PROFILES
from appearance import CANVAS, INK, MUTED, dark_title_bar


LOGGER = logging.getLogger(__name__)


def replace_waiting(items, value):
    try:
        items.put_nowait(value)
    except queue.Full:
        try:
            items.get_nowait()
        except queue.Empty:
            pass
        items.put_nowait(value)


class SpeechFragment:
    def __init__(self, rate, publish, profile="quality"):
        self.maximum, self.pause = PROFILES[profile]
        self.rate = rate
        self.publish = publish
        self.leading = deque(maxlen=4)
        self.blocks = []
        self.size = self.voiced = self.silence = 0

    def accept(self, pcm):
        level = np.linalg.norm(pcm.astype(np.float32)) / (32768 * np.sqrt(pcm.size))
        audible = level >= 0.003
        if not self.blocks:
            if not audible:
                self.leading.append(pcm)
                return
            self.blocks.extend(self.leading)
            self.size = sum(block.size for block in self.blocks)
            self.leading.clear()
        self.blocks.append(pcm)
        self.size += pcm.size
        if audible:
            self.voiced += pcm.size
            self.silence = 0
        else:
            self.silence += pcm.size
        if self.silence >= self.rate * self.pause or self.size >= self.rate * self.maximum:
            self.flush()

    def flush(self):
        if self.voiced >= self.rate * 0.16:
            keep = self.size - max(0, self.silence - self.rate // 10)
            self.publish(np.concatenate(self.blocks)[:keep])
        self.blocks.clear()
        self.size = self.voiced = self.silence = 0


def resample(pcm, rate):
    frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
    frame.sample_rate = rate
    converter = av.AudioResampler(format="s16", layout="mono", rate=16000)
    frames = converter.resample(frame) + converter.resample(None)
    return np.concatenate([frame.to_ndarray().ravel() for frame in frames]).astype(np.float32) / 32768


class DesktopCapture:
    def __init__(self, models, pieces, publish):
        self.models = models
        self.pieces = pieces
        self.publish = publish
        self.stop = threading.Event()
        self.audio = queue.Queue(maxsize=1)
        self.text = queue.Queue(maxsize=1)
        for job in (self.capture, self.recognize, self.translate):
            threading.Thread(target=job, daemon=True).start()

    def capture(self):
        try:
            import pyaudiowpatch as pyaudio

            with pyaudio.PyAudio() as engine:
                device = engine.get_default_wasapi_loopback()
                channels = int(device["maxInputChannels"])
                rate = int(device["defaultSampleRate"])
                fragment = SpeechFragment(rate, lambda pcm: replace_waiting(self.audio, (pcm, rate)), self.models.profile)
                fragment_lock = threading.Lock()
                last_audio = time.monotonic()

                def on_audio(data, _frames, _times, _flags):
                    nonlocal last_audio
                    if self.stop.is_set():
                        return None, pyaudio.paComplete
                    if data:
                        pcm = np.frombuffer(data, dtype="<i2").reshape(-1, channels)
                        mono = pcm.mean(axis=1).astype(np.int16)
                        with fragment_lock:
                            last_audio = time.monotonic()
                            fragment.accept(mono)
                    return None, pyaudio.paContinue

                with engine.open(
                    input=True, input_device_index=device["index"], format=pyaudio.paInt16,
                    channels=channels, rate=rate, frames_per_buffer=max(1, rate * 30 // 1000),
                    stream_callback=on_audio,
                ) as stream:
                    self.publish("status", "Включите видео с английской речью.")
                    while not self.stop.wait(0.04):
                        if not stream.is_active():
                            raise OSError("WASAPI capture stopped")
                        with fragment_lock:
                            if fragment.blocks and time.monotonic() - last_audio >= fragment.pause:
                                fragment.flush()
        except Exception:
            LOGGER.exception("Windows playback capture failed")
            self.publish("status", "Не удалось захватить звук. Проверьте устройство вывода и откройте субтитры снова.")
            self.stop.set()

    def recognize(self):
        while not self.stop.is_set():
            try:
                pcm, rate = self.audio.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                text = self.models.recognize(resample(pcm, rate))
                if text and not self.stop.is_set():
                    replace_waiting(self.text, text)
            except Exception:
                LOGGER.exception("Local desktop recognition failed")
                self.publish("status", "Ошибка распознавания. Подробности в server.log.")

    def translate(self):
        while not self.stop.is_set():
            try:
                text = self.text.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                caption = ""
                next_update = 0.0
                with self.models.completion(text, True) as upstream:
                    for piece in self.pieces(upstream):
                        if self.stop.is_set():
                            return
                        caption += piece
                        now = time.monotonic()
                        if now >= next_update and caption.strip():
                            self.publish("partial", caption.strip())
                            next_update = now + 0.04
                if caption.strip():
                    self.publish("final", caption.strip())
            except Exception:
                LOGGER.exception("Local desktop translation failed")
                self.publish("status", "Ошибка перевода. Подробности в server.log.")


class DesktopOverlay:
    def __init__(self, parent, models, pieces, on_close):
        self.on_close = on_close
        self.events = queue.SimpleQueue()
        self.closed = False
        self.history = deque(maxlen=40)
        self.window = tk.Toplevel(parent)
        self.window.title("Субтитры · перевод на ПК")
        self.window.configure(bg=CANVAS)
        self.window.attributes("-topmost", True)
        self.window.attributes("-alpha", 0.87)
        width = min(780, self.window.winfo_screenwidth() - 48)
        height = 190
        left = (self.window.winfo_screenwidth() - width) // 2
        top = max(0, self.window.winfo_screenheight() - height - 90)
        self.window.geometry(f"{width}x{height}+{left}+{top}")
        self.window.minsize(285, 105)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.caption = tk.Text(
            self.window, bg=CANVAS, fg=INK, borderwidth=0, highlightthickness=0,
            wrap="word", padx=16, pady=10, font=("Segoe UI", 18), state="disabled",
        )
        self.caption.tag_configure("history", foreground=MUTED)
        self.caption.pack(expand=True, fill="both")
        self.render("Подключение к звуку Windows…")
        self.capture = DesktopCapture(models, pieces, lambda kind, text: self.events.put((kind, text)))
        self.timer = self.window.after(30, self.refresh)
        dark_title_bar(self.window)

    def render(self, active):
        self.caption.configure(state="normal")
        self.caption.delete("1.0", "end")
        if self.history:
            self.caption.insert("end", "\n".join(self.history), "history")
            self.caption.insert("end", "\n")
        self.caption.insert("end", active)
        self.caption.mark_set("insert", "end")
        self.caption.see("end")
        self.caption.configure(state="disabled")

    def refresh(self):
        try:
            while True:
                kind, text = self.events.get_nowait()
                self.render(text)
                if kind == "final":
                    self.history.append(text)
        except queue.Empty:
            self.timer = self.window.after(30, self.refresh)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.capture.stop.set()
        self.window.after_cancel(self.timer)
        self.window.destroy()
        self.on_close()
