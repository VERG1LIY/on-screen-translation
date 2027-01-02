from dataclasses import replace
import hashlib
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).parent / "cs2"))

from ost_config import Store, WHISPER, MODEL, DIGEST


class RegionTests(unittest.TestCase):
    def test_drag_and_clipping(self):
        from ost_region import box_for, lines_from
        for a,b in [((400,240),(0,0)), ((0,240),(400,0)),((0,0),(400,240)),((400,0),(0,240))]:
            self.assertEqual(box_for(a,b),(0,0,400,240))
        rows = [([(-6,18),(218,20),(216,70),(11,70)], ' More new products ',0.95),
                ([(300,191),(430,191),(430,267),(300,265)], 'Learn More',0.99)]
        lines = list(lines_from(rows,400,240))
        self.assertEqual([r for r,t in lines],[(0,18,218,70),(300,191,400,240)])

    def test_merge_same_line_words_only(self):
        from ost_region import lines_from
        def row(x, y, text):
            return [(x,y),(x+80,y),(x+80,y+24),(x,y+24)], text, .97
        rows = [row(100,9,"products"),row(10,10,"More new"),row(240,10,"Prices"),row(10,42,"Help")]
        self.assertEqual(lines_from(rows,400,240), [
            ((10,9,180,34),"More new products"), ((240,10,320,34),"Prices"), ((10,42,90,66),"Help")])

    def test_label_fits_ocr_box(self):
        from PIL import Image
        from ost_region import tile
        for width in range(1,182,4):
            im = Image.new("RGB",(400,240))
            rect = 70,18,70+width,70
            tile(im,rect,'Узнать больше')
            left,top,right,bottom = im.getbbox()
            self.assertTrue(left >= rect[0]-3 and top >= rect[1]-3)
            self.assertTrue(right <= rect[2]+3 and bottom <= rect[3]+3)


class PaletteTests(unittest.TestCase):
    def test_tonal_surfaces_and_text(self):
        from ost_palette import rgb, tones
        def luminance(code):
            def linear(c):
                return c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4
            return sum(k*linear(c) for k,c in zip((.2126,.7152,.0722), rgb(code)))
        for light in (False, True):
            for seed in ("#586bdb", "#e45126", "#34a879", "#ffffff", "#000000",
                         "#ffff00", "#00ffff", "#0000ff", "#ff00ff", "#ff0000", "#00ff00"):
                palette = tones(seed, light)
                def ratio(a, b):
                    a, b = luminance(palette[a]), luminance(palette[b])
                    return (max(a,b)+.05)/(min(a,b)+.05)
                for fg, surfaces in (("TEXT", "BG PANEL FIELD SIDE LINE"),
                                     ("DIM", "PANEL BG SIDE"), ("LIME", "PANEL BG"),
                                     ("ON_PRIMARY", "SOURCE TARGET PRIMARY HOVER")):
                    for bg in surfaces.split():
                        self.assertGreaterEqual(ratio(fg, bg), 4.5, (seed,light,fg,bg))
                self.assertLess(ratio("PRIMARY","PANEL"), 2.4)
                self.assertLess(ratio("SOURCE","TARGET"), 1.3)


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

    def test_manual_stop_persists_until_mode_start(self):
        voice = replace(self.store.load(), mode="voice", hold_speech=True)
        self.store.save(voice)
        self.assertTrue(self.store.load().blocked())
        chat = replace(self.store.load(), mode="chat")
        self.assertFalse(chat.blocked())
        self.assertTrue(chat.resume().hold_speech)
        self.assertFalse(voice.resume().blocked())
        self.assertTrue(replace(chat, hold_translation=True).blocked())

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
