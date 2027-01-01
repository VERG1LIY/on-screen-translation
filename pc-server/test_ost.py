from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).parent / "cs2"))

from ost_config import Store, WHISPER, MODEL, DIGEST


class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.store = Store(base / "on-screen translation CODEX" / "pc-server", base / "bundle")
        self.models = base / "model"
        self.speech = self.models / WHISPER
        self.speech.mkdir(parents=True)
        for name in ("model.bin", "config.json", "tokenizer.json"):
            (self.speech / name).touch()
        self.gguf = self.models / MODEL
        self.gguf.write_bytes(b"GGUF")

    def test_existing(self):
        cfg = self.store.load()
        self.assertEqual(cfg.translation, str(self.gguf))
        self.assertEqual(cfg.speech, str(self.speech))
        self.assertEqual(cfg.digest, DIGEST)
        self.assertEqual(self.store.runtime, self.models.parent / "on-screen translation CODEX/.local/pc-server")

    def test_chat_without_speech(self):
        cfg = replace(self.store.load(), speech="")
        cfg.validate_mode()
        with self.assertRaises(ValueError):
            replace(cfg, mode="voice").validate_mode()

    def test_persistence(self):
        model = self.models / "мой перевод.gguf"
        model.write_bytes(b"GGUF1")
        cfg = self.store.load().update_models(model, self.speech / "model.bin")
        self.assertEqual(cfg.digest, hashlib.sha256(b"GGUF1").hexdigest())
        cfg = replace(cfg, mode="voice", backend="gpu", profile="ultra", sound=False)
        self.store.save(cfg)
        self.assertEqual(cfg, self.store.load())
        self.assertEqual(cfg.speech, str(self.speech))

    def test_format(self):
        bad = self.models / "bad.gguf"
        bad.write_bytes(b"oops")
        with self.assertRaises(ValueError):
            self.store.load().update_models(bad, self.speech)
        with self.assertRaises(ValueError):
            self.store.load().update_models(self.gguf, self.models)

    def test_existing_chat_directory(self):
        p = self.store.runtime.parent / "cs2/model" / MODEL
        p.parent.mkdir(parents=True)
        self.gguf.rename(p)
        self.assertEqual(self.store.load().translation, str(p))

    def test_bad_json(self):
        self.store.runtime.mkdir(parents=True)
        self.store.path.write_text("bad")
        self.assertEqual(self.store.load(), self.store.defaults())

    def test_custom_path_never_silently_changes(self):
        cfg = self.store.load()
        self.store.save(cfg)
        self.gguf.unlink()
        self.assertEqual(self.store.load(), cfg)
        with self.assertRaises(ValueError):
            self.store.load().validate_mode()

if __name__ == "__main__":
    unittest.main()
