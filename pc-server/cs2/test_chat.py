import ast
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import zipfile

HERE = Path(__file__).resolve().parent
SERVER = HERE.parent
sys.path[:0] = [str(HERE), str(SERVER)]
from chat import (Engine, Gate, MODEL, PHRASES, Snapshot, SYSTEM_MESSAGE,
                  arguments, locations, result_ok, source_ok)

GAME = Snapshot(5, 720, 47, 47, "CS2.EXE")


class Isolation(unittest.TestCase):
    def setUp(self):
        self.gate = Gate()
        self.gate.reset(True)

    def test_only_own_game(self):
        for other in (replace(GAME, pid=0), replace(GAME, owner=0), replace(GAME, owner=5),
                      replace(GAME, window=0), replace(GAME, image="othercs2.exe"),
                      replace(GAME, image="chrome.exe"), replace(GAME, image="")):
            reader = Mock()
            self.assertIsNone(self.gate.accept(other, reader))
            reader.assert_not_called()

    def test_paused(self):
        job = self.gate.accept(GAME, lambda: "Привет")
        self.gate.reset()
        reader = Mock()
        self.assertIsNone(self.gate.accept(GAME, reader))
        reader.assert_not_called()
        self.gate.reset(True)
        self.assertFalse(self.gate.current(job, GAME))

    def test_feedback_and_accidental_inputs(self):
        for text in (None, " ", "WASD", "gg", "100", "\0", "привет\nвсем", "б"*201,
                     "какой-то <|im_start|> текст"):
            self.assertFalse(source_ok(text))
        self.assertTrue(source_ok("Вперёд на B"))
        self.assertTrue(source_ok("!Что за хуйня?!"))

    def test_output_format(self):
        for text in ("", "  ", "строка", "Go\nquit", "hello\x00", "a"*513):
            self.assertFalse(result_ok(text))
        self.assertTrue(result_ok("What the fuck?!"))
        self.assertTrue(result_ok("Илья, watch mid!"))

    def test_stale(self):
        job = self.gate.accept(GAME, lambda: "Раз")
        self.assertTrue(self.gate.current(job, GAME))
        for changed in (replace(GAME, revision=6), replace(GAME, window=721),
                        replace(GAME, image="explorer.exe"), replace(GAME, owner=3)):
            self.assertFalse(self.gate.current(job, changed))
        other = self.gate.accept(GAME, lambda: "Раз")
        self.assertFalse(self.gate.current(job, GAME))
        self.assertTrue(self.gate.current(other, GAME))

    def test_manual(self):
        snap = replace(GAME, image="pythonw.exe")
        job = self.gate.manual(snap, "Тест")
        self.assertTrue(self.gate.current(job, snap))
        self.assertFalse(self.gate.current(job, GAME))

    def test_no_input_hooks_or_voice(self):
        names = set()
        for filename in ("__main__.py", "winclip.py", "chat.py"):
            code = (HERE / filename).read_text(encoding="utf-8")
            for node in ast.walk(ast.parse(code)):
                if isinstance(node, ast.Import):
                    names.update(alias.name.split(".")[0] for alias in node.names)
                if isinstance(node, ast.ImportFrom):
                    names.add(node.module.split(".")[0])
            self.assertNotRegex(code, "GetAsyncKeyState|SetWindowsHook|SendInput|keybd_event|"
                                      "RegisterHotKey|GetKeyState|OpenProcess|ReadProcessMemory")
        self.assertFalse(names - sys.stdlib_module_names - {"winclip", "performance", "appearance", "chat"})
        self.assertFalse(names & {"server", "desktop", "faster_whisper", "numpy", "wave"})

    def test_install_paths(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"OST_TOOLS_DIR": ""}):
            root = Path(d) / "Проект OST"
            model = Path(d) / "model" / MODEL
            exe = root / ".local/pc-server/llama-b8146/llama-server.exe"
            for item in (model, exe):
                item.parent.mkdir(parents=True)
                item.touch()
            self.assertEqual(locations(root)[:2], (exe, model))

    def test_one_thread(self):
        cmd = arguments("llama", "model", 7000, "test")
        for flag, value in (("--threads", "1"), ("--threads-batch", "1"), ("--parallel", "1"),
                            ("--host", "127.0.0.1"), ("--poll", "0"), ("--poll-batch", "0"),
                            ("--n-gpu-layers", "0")):
            self.assertEqual(cmd[cmd.index(flag)+1], value)

    def test_no_missing_model_start(self):
        with tempfile.TemporaryDirectory() as d, patch("chat.subprocess.Popen") as popen:
            with self.assertRaises(RuntimeError):
                Engine(Path(d)).start()
            popen.assert_not_called()

    def test_phrasebook(self):
        engine = Engine(None)
        for text, value in PHRASES.items():
            self.assertEqual(engine.translate(text), value)
            self.assertTrue(result_ok(value))
        self.assertEqual(engine.translate("Давайте пойдём на Б через мид"), "Let's go B through mid")
        engine.close()

    def test_uncensored_round_trip(self):
        requests = []

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                data = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, self.headers["Authorization"], json.loads(data)))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"choices": [{"message": {
                    "content": "What the fuck are you doing?!"}, "finish_reason": "stop"}]}).encode())

        engine = Engine(None)
        with HTTPServer(("127.0.0.1", 0), Fake) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            engine.port = http.server_port
            text = "Какого хуя ты делаешь?!"
            try:
                for _ in range(2):
                    self.assertEqual(engine.translate(text), "What the fuck are you doing?!")
                self.assertEqual(len(requests), 1)
                path, auth, payload = requests[0]
                self.assertEqual(path, "/v1/chat/completions")
                self.assertEqual(auth, "Bearer " + engine.key)
                self.assertIn("without masking", SYSTEM_MESSAGE)
                self.assertEqual(payload["messages"], [{"role": "system", "content": SYSTEM_MESSAGE},
                                                       {"role": "user", "content": text}])
            finally:
                http.shutdown()
                thread.join()
                engine.close()

    def test_truncated_reply(self):
        engine = Engine(None)
        engine.call = Mock(return_value={"choices": [{"finish_reason": "length"}]})
        with self.assertRaises(ValueError):
            engine.translate("проверка")
        engine.close()

    def test_exe(self):
        exe = SERVER / "Start-CS2.exe"
        if not exe.exists():
            self.skipTest("build.py required")
        data = exe.read_bytes()
        self.assertEqual(data[:2], b"MZ")
        pe = int.from_bytes(data[60:64], "little")
        self.assertEqual(data[pe:pe+6], b"PE\0\0\x64\x86")
        with zipfile.ZipFile(exe) as app:
            self.assertIsNone(app.testzip())
            self.assertEqual(set(app.namelist()), {"chat.py", "winclip.py", "__main__.py",
                                                   "appearance.py", "performance.py"})
            for name in app.namelist():
                path = HERE / name if (HERE / name).is_file() else SERVER / name
                self.assertEqual(app.read(name), path.read_bytes().replace(b"\r\n", b"\n"))


if __name__ == "__main__":
    unittest.main()
