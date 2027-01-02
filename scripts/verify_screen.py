"""Disposable AVD only: use a local translation fixture; no real user data."""
import json
import os
import tempfile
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


def install_sample():
    # Android Settings hides third-party overlays. Use a separate ordinary app
    # with known English text, no permissions, and no dependency on the network.
    sdk = Path(os.environ["ANDROID_HOME"])
    tools = sdk / "build-tools/35.0.0"
    android = sdk / "platforms/android-35/android.jar"
    if not android.exists():
        android = sdk / "platforms/android-35-ext15/android.jar"
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        def run(*cmd):
            sp.run(cmd, cwd=work, check=True)
        (root / "AndroidManifest.xml").write_text("""
        <manifest xmlns:android="http://schemas.android.com/apk/res/android" package="test.ost.page">
            <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="34"/>
            <application android:theme="@android:style/Theme.Material.Light.NoActionBar">
                <activity android:name=".Page" android:exported="true"/>
            </application>
        </manifest>""")
        (root / "Page.java").write_text("""
        package test.ost.page;
        import android.widget.*;
        public class Page extends android.app.Activity {
            @Override public void onCreate(android.os.Bundle state) {
                super.onCreate(state);
                LinearLayout page = new LinearLayout(this);
                page.setOrientation(LinearLayout.VERTICAL);
                page.setPadding(68, 220, 68, 80);
                for (String line : new String[]{"More new products","Explore our phones","Learn more"}) {
                    TextView text = new TextView(this);
                    text.setText(line);
                    text.setTextSize(30);
                    text.setTextColor(0xff172236);
                    text.setPadding(10,45,10,90);
                    page.addView(text);
                }
                setContentView(page);
            }
        }""")
        run("javac","--release","11","-classpath",android,"Page.java")
        run(tools/"d8","--min-api","29","--lib",android,"Page.class")
        run(tools/"aapt2","link","-I",android,"--manifest","AndroidManifest.xml","-o","page.apk")
        run("zip","-q","page.apk","classes.dex")
        run("keytool","-genkeypair","-keystore","sample.p12","-alias","sample","-keyalg","RSA",
            "-storepass","temporary","-dname","CN=AVD")
        run(tools/"apksigner","sign","--ks","sample.p12","--ks-pass","pass:temporary","page.apk")
        run("adb","install","page.apk")


def verify_pairing():
    import ssl
    import hashlib
    paired = threading.Event()

    class PairHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == '/v1/pair'
            assert self.headers['Authorization'] == 'Bearer ' + 'a'*32
            assert not paired.is_set()
            paired.set()
            body = json.dumps({'token': 'b'*32}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1',8443),PairHandler) as https:
        key, crt = Path(tmp)/'key.pem', Path(tmp)/'cert.pem'
        sp.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',key,'-out',crt,
                '-days','1','-subj','/CN=OST','-addext','subjectAltName=IP:10.0.2.2'],check=True)
        pub = sp.check_output(['openssl','x509','-in',crt,'-pubkey','-noout'])
        der = sp.check_output(['openssl','pkey','-pubin','-outform','DER'],input=pub)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(crt,key)
        https.socket = ctx.wrap_socket(https.socket,server_side=True)
        threading.Thread(target=https.serve_forever,daemon=True).start()
        wait('^Модели$')
        hide_keyboard()
        wait('^ПК по Wi-Fi$')
        hide_keyboard()
        wait('Сканировать QR-код', False)
        wait('^lan_code$')
        time.sleep(1)
        shell('input','text','OST3:10.0.2.2:'+hashlib.sha256(der).hexdigest()+':'+'a'*32)
        hide_keyboard()
        wait('^Подключить ПК$')
        assert paired.wait(15), 'Missing pinned pairing POST'
        wait('^Модели$')
        wait('Сохранён ПК',False)
        print('Pinned LAN pairing OK',flush=True)
        https.shutdown()


def run():
    install_sample()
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
    shell('am','start','-W','-n','test.ost.page/.Page')
    wait('More new products',False)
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
        assert len(requests)>before and any('products' in s.lower() for s in requests[before:])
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
        verify_pairing()
    except Exception:
        screenshot('failure')
        print(shell('logcat','-d','-t','400','AndroidRuntime:E','OnScreenTranslation:W','OST.Screen:I','TextRecognizer:W','MediaProjection:W','*:S').decode(errors='replace'))
        raise
    finally:
        shell('am','force-stop',APP)
        shell('wm','density','reset')
        server.shutdown()
