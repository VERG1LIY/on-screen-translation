"""Disposable AVD. Verify package replacement, retained state and the update UI."""
from pathlib import Path
import subprocess as sp
import time
from xml.etree import ElementTree
import re

app = 'io.github.verg1liy.onscreentranslation.ost'


def adb(*args):
    return sp.check_output(['adb', *args], timeout=60)


def screen():
    adb('shell', 'uiautomator', 'dump', '/sdcard/update.xml')
    return list(ElementTree.fromstring(adb('exec-out', 'cat', '/sdcard/update.xml')).iter('node'))


def start():
    adb('shell','am','start','-W','-n', app+'/io.github.verg1liy.onscreentranslation.MainActivity')
    time.sleep(2)


def install_check():
    start()
    adb('shell','pm','grant',app,'android.permission.CAMERA')
    assert b'versionCode=13 ' in adb('shell','dumpsys','package',app)
    denied = sp.run(['adb','install','-r','wrong.apk'],capture_output=True,timeout=60)
    assert denied.returncode and b'INSTALL_FAILED_UPDATE_INCOMPATIBLE' in denied.stderr+denied.stdout, denied
    assert b'Success' in adb('install','-r','next.apk')
    info = adb('shell','dumpsys','package',app)
    assert b'versionCode=14 ' in info and b'android.permission.CAMERA: granted=true' in info
    print('Upgrade retained camera permission and rejected foreign signer')
    start()
    for _ in range(5):
        nodes = screen()
        target = next((n for n in nodes if 'Обновления' in (n.get('text'),n.get('content-desc'))),None)
        if target is not None:
            x,y,r,b = map(int,re.findall(r'\d+',target.get('bounds')))
            adb('shell','input','tap',str((x+r)//2),str((y+b)//2))
            break
        adb('shell','input','swipe','500','1700','500','400','400')
    else:
        raise RuntimeError('Updates button not found')
    time.sleep(4)
    labels = [n.get('text','') for n in screen()]
    print('Update UI',labels)
    assert any('Установлена версия 0.8.2' in v for v in labels)
    assert not any('токен' in v.lower() for v in labels)


try:
    install_check()
finally:
    Path('phone-update.png').write_bytes(adb('exec-out','screencap','-p'))
