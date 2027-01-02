"""Disposable AVD only: use a local translation fixture; no real user data."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import subprocess as sp
import threading
import time
from pathlib import Path
from xml.etree import ElementTree

APP = 'io.github.verg1liy.onscreentranslation.preview'
requests = []


class Fixture(BaseHTTPRequestHandler):
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        text = payload['messages'][-1]['content']
        requests.append(text)
        print('OCR:', text, flush=True)
        body = json.dumps({'choices': [{'message': {'content': 'Перевод текста'}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def adb(*args):
    return sp.check_output(['adb', *args], timeout=35)


def shell(*args):
    return adb("shell", *args)


def nodes():
    shell('uiautomator', 'dump', '/sdcard/test-ost.xml')
    return list(ElementTree.fromstring(adb('exec-out', 'cat', '/sdcard/test-ost.xml')).iter('node'))


def tap(node):
    x, y, r, b = map(int, re.findall(r'\d+', node.get('bounds')))
    shell('input', 'tap', str((x+r)//2), str((y+b)//2))


def wait(label, click=True, tries=4):
    found = []
    for _ in range(tries):
        time.sleep(1)
        try:
            tree = nodes()
        except (ElementTree.ParseError, sp.SubprocessError):
            continue
        found = [item for n in tree for item in (n.get('text'), n.get('content-desc'),
                 n.get('resource-id').split('/')[-1]) if item]
        if any('Quickstep' in s for s in found) and 'Close app' in found:
            tap(next(n for n in tree if n.get('text') == 'Close app'))
            continue
        for n in tree:
            if any(re.search(label, item or '', re.I) for item in (
                    n.get('text'), n.get('content-desc'), n.get('resource-id').split('/')[-1])):
                if click:
                    tap(n)
                return n
    raise RuntimeError((label,found))


def screenshot(name):
    Path("phone-"+name+".png").write_bytes(adb("exec-out", "screencap", "-p"))


def hide_keyboard():
    time.sleep(.8)
    if b'mInputShown=true' in shell('dumpsys','input_method'):
        shell('input','keyevent','BACK')


def run():
    shell('am', 'force-stop', APP)
    shell('wm','density','300')
    shell('appops','set',APP,'SYSTEM_ALERT_WINDOW','allow')
    adb('reverse','tcp:18088','tcp:18088')
    shell('am','start','-W','-n', APP+'/io.github.verg1liy.onscreentranslation.MainActivity')
    wait('^Модели$')
    hide_keyboard()
    wait('^Свои серверы$')
    hide_keyboard()
    for field,value in [('translation_address','http://127.0.0.1:18088/v1/chat/completions'),
                        ('translation_model','test')]:
        wait('^'+field+'$')
        time.sleep(.5)
        shell('input','text',value)
        hide_keyboard()
    wait('^Сохранить модели$')
    wait('^Перевести экран$')
    wait('^Включить$')
    wait('^(Start now|Start recording|Share screen|Start sharing|Share|button1)$')
    wait('Кнопка «Ая» активна',False)
    shell('am','start','-W','-a','android.settings.SETTINGS')
    time.sleep(2)
    screenshot('bubble')
    # UiAutomator's default tree omits non-focusable application overlays.
    # This disposable Pixel 6 is 1080 x 2400 at 300dpi. Tap the actual bubble.
    def events():
        return shell('logcat','-d','-s','OST.Screen:I','*:S').count(b'Overlay drawn')
    for _ in range(2):
        before = len(requests)
        old = events()
        shell('input','tap','1000','970')
        for attempt in range(45):
            time.sleep(1)
            if events() > old:
                break
        else:
            raise RuntimeError("Timed out waiting for translated overlay")
        assert len(requests)>before and any(re.search('[a-z]{3}', s, re.I) for s in requests[before:])
        shell('input','tap','520','850')
        time.sleep(1)
    shell('input','swipe','1000','970','1000','970','1200')
    time.sleep(1)
    shell('am','start','-W','-n', APP+'/io.github.verg1liy.onscreentranslation.MainActivity')
    wait('^Перевести экран$', False)
    print('OCR: two independent successful one-shot captures',flush=True)


with ThreadingHTTPServer(('127.0.0.1',18088), Fixture) as server:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        run()
    except Exception:
        screenshot('failure')
        print(shell('logcat','-d','-t','400','AndroidRuntime:E','OnScreenTranslation:W','*:S').decode(errors='replace'))
        raise
    finally:
        shell('am','force-stop',APP)
        shell('wm','density','reset')
        server.shutdown()
