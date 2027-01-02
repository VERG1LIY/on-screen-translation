"""Regression tests require only the existing project runtime, no network/models."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import threading
from contextlib import contextmanager
from urllib.error import URLError
from unittest.mock import patch
import numpy as np
from performance import PROFILES, verify_model
from desktop import SpeechFragment
from server import Models


class CacheTests(unittest.TestCase):
    def test_skip_rehash_and_detect_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "model.gguf"
            cache = Path(directory) / "verified.json"
            path.write_bytes(b"good")
            expected = hashlib.sha256(b"good").hexdigest()
            self.assertFalse(verify_model(path, expected, cache))
            with patch("hashlib.file_digest", side_effect=AssertionError):
                self.assertTrue(verify_model(path, expected, cache))
            self.assertFalse(verify_model(path, expected, cache, force=True))
            replacement = path.with_suffix(".tmp")
            replacement.write_bytes(b"evil")
            replacement.replace(path)
            with self.assertRaises(ValueError):
                verify_model(path, expected, cache)
            self.assertFalse(cache.exists())

    def test_changes_and_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path, cache = [Path(directory) / name for name in ("model", "cache")]
            path.write_bytes(b"good")
            digest = hashlib.sha256(b"good").hexdigest()
            cache.write_text("{", encoding="utf-8")
            self.assertFalse(verify_model(path, digest, cache))
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                verify_model(path, digest, cache)

class ChunkTests(unittest.TestCase):
    def test_limits_and_silence(self):
        rate = 16000
        block = int(rate * 0.03)
        speech = np.full(block, 2000, dtype=np.int16)
        silence = np.zeros(block, dtype=np.int16)
        for profile, (maximum, pause) in PROFILES.items():
            output = []
            fragment = SpeechFragment(rate, output.append, profile)
            for _ in range(50):
                fragment.accept(silence)
            self.assertFalse(output)
            for _ in range(100):
                fragment.accept(speech)
            first = output[0]
            self.assertLessEqual(len(first), rate * maximum + block)
            self.assertGreaterEqual(len(first), rate * maximum)
            for _ in range(20):
                fragment.accept(silence)
            self.assertFalse(fragment.blocks)

class BackendTests(unittest.TestCase):
    def model(self):
        model = Models.__new__(Models)
        model.translation_lock = threading.Lock()
        model.translation_disabled = threading.Event()
        model.backend = "gpu"
        model.origin = "http://127.0.0.1:12345"
        model.token = "fixture"
        model.start_cpu_fallback = lambda: setattr(model, "backend", "cpu")
        return model

    def test_gpu_fallback_before_first_response(self):
        model = self.model()
        @contextmanager
        def success():
            yield "cpu fixture"
        response = success()
        with patch("server.LOCAL_HTTP.open", side_effect=[URLError("GPU failed"), response]) as request:
            with model.completion("hello", True) as output:
                self.assertIs(output, response)
            self.assertEqual(model.backend, "cpu")
            self.assertEqual(request.call_count, 2)

    def test_manual_stop_blocks_fallback(self):
        model = self.model()
        model.llama = None
        model.unload("translation")
        with patch("server.LOCAL_HTTP.open") as request:
            with self.assertRaises(InterruptedError):
                with model.completion("hello", True):
                    self.fail("unexpected completion")
            request.assert_not_called()
        self.assertEqual(model.backend, "gpu")

    def test_no_retry_midstream(self):
        model = self.model()
        @contextmanager
        def success():
            yield "gpu fixture"
        with patch("server.LOCAL_HTTP.open", return_value=success()) as request:
            with self.assertRaises(OSError):
                with model.completion("hello", True):
                    raise OSError("stream interrupted")
            self.assertEqual(request.call_count, 1)
            self.assertEqual(model.backend, "gpu")

if __name__ == "__main__":
    unittest.main()
