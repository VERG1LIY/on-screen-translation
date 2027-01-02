"""Portable model discovery and persistent options. No speech imports."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from dataclasses import dataclass, asdict, replace
from performance import PROFILES, read_preferences
from chat import MODEL, DIGEST

REV = "ef77d90526ccd62cde3808ee70626a01e5cf83e4"
WHISPER = Path("hf-cache/models--Systran--faster-distil-whisper-small.en/snapshots") / REV


def checked_path(text, speech=False):
    p = Path(os.path.expandvars(str(text).strip().strip('"'))).expanduser()
    if not p.is_absolute():
        raise ValueError("Укажите полный путь к модели.")
    if speech:
        if p.name.casefold() == "model.bin":
            p = p.parent
        for name in ("model.bin", "config.json", "tokenizer.json"):
            if not (p / name).is_file():
                raise ValueError("В папке faster-whisper отсутствует " + name)
    else:
        if not p.is_file() or p.suffix.lower() != ".gguf":
            raise ValueError("Выберите существующий файл .gguf")
        with p.open("rb") as f:
            if f.read(4) != b"GGUF":
                raise ValueError("У файла нет заголовка GGUF.")
    return str(p)


@dataclass(frozen=True)
class Options:
    translation: str
    speech: str
    digest: str = DIGEST
    mode: str = "chat"
    backend: str = "cpu"
    profile: str = "quality"
    ip: str = ""
    sound: bool = True
    hold_translation: bool = False
    hold_speech: bool = False

    def blocked(self):
        return self.hold_translation or (self.mode == "voice" and self.hold_speech)

    def resume(self):
        return replace(self, hold_translation=False,
                       hold_speech=self.hold_speech and self.mode != "voice")


    def update_models(self, translation, speech):
        """Pin a custom file on explicit selection only. Never replace the stock digest."""
        path = checked_path(translation)
        voice = checked_path(speech, True) if speech else ""
        if Path(path).name.casefold() == MODEL.casefold():
            digest = DIGEST
        else:
            with open(path, "rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
        return replace(self, translation=path, speech=voice, digest=digest)

    def validate_mode(self):
        checked_path(self.translation)
        if self.mode == "voice":
            checked_path(self.speech, True)


class Store:
    def __init__(self, install, bundle):
        self.install = install
        root = install.parent if install.name.lower() == "pc-server" else install
        self.runtime = root / ".local" / "pc-server"
        self.path = self.runtime / "ost-settings.json"
        self.bundle = bundle
        self.folders = [root.parent / "model", root / "model", root / ".local/cs2/model",
                        install / "model", root.parent / ".local/cs2/model"]

    def engine(self, gpu=False):
        folder = "llama-b8146" + ("-vulkan" if gpu else "")
        binary = self.bundle / folder / "llama-server.exe"
        if not binary.is_file():
            binary = self.runtime / folder / "llama-server.exe"
        return binary

    def defaults(self):
        def find(name):
            return next((str(folder / name) for folder in self.folders if (folder / name).exists()), "")
        return Options(find(MODEL), find(WHISPER), **read_preferences(self.runtime))

    def load(self):
        defaults = self.defaults()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            cfg = Options(**raw)
            if (cfg.mode not in ("chat", "voice") or cfg.backend not in ("cpu", "gpu")
                    or type(cfg.hold_translation) is not bool or type(cfg.hold_speech) is not bool
                    or cfg.profile not in PROFILES or type(cfg.sound) is not bool
                    or not all(isinstance(s, str) for s in (cfg.translation, cfg.speech, cfg.ip, cfg.digest))
                    or len(cfg.digest) != 64):
                raise ValueError("Bad preferences")
            if Path(cfg.translation).name.casefold() == MODEL.casefold():
                cfg = replace(cfg, digest=DIGEST)
            return cfg
        except (OSError, ValueError, TypeError):
            return defaults

    def save(self, cfg):
        self.runtime.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.runtime, mode="w", encoding="utf-8", delete=False) as out:
            json.dump(asdict(cfg), out, ensure_ascii=False, indent=2)
        try:
            os.replace(out.name, self.path)
        finally:
            Path(out.name).unlink(missing_ok=True)
