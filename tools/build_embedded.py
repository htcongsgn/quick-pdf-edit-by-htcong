"""Build an offline Windows x64 installer with Python 3.12 and NSIS 3.
Run with Python 3.12 and makensis on PATH. All downloads are hash-checked.
"""
from pathlib import Path
import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'build' / 'offline_cache'
APP = ROOT / 'dist' / 'Quick PDF Edit by HTCONG'
RT = APP / '_qpe210'
OUT = ROOT / 'installer_output'
PY_ZIP = 'python-3.12.10-embed-amd64.zip'
WHEELS = {
    'pyside6_essentials-6.11.2-cp310-abi3-win_amd64.whl': 'c8a29def77032773a30879f7f24415b5395ad08592d147c170824ef4c735dfc1',
    'shiboken6-6.11.2-cp310-abi3-win_amd64.whl': '6ab0eba1c904455df621f9a6df3ca2bb896bab8670572d2bc4e37804ae91f19a',
    'pymupdf-1.28.2-cp310-abi3-win_amd64.whl': 'ebd244918798502d7b4504c90410d1711a4d7675a32584ca30f1bab419ecbffe',
    'fonttools-4.66.0-cp312-cp312-win_amd64.whl': '1d120ea0f5260b04e9b5ac0d9239efde4c23d990347d5d5889cdd37221726fec',
}
QT_FILES = {
    'QtCore.pyd', 'QtGui.pyd', 'QtWidgets.pyd', 'Qt6Core.dll', 'Qt6Gui.dll',
    'Qt6Widgets.dll', 'pyside6.abi3.dll', 'plugins/platforms/qwindows.dll',
    'plugins/styles/qmodernwindowsstyle.dll', 'plugins/imageformats/qjpeg.dll',
    'plugins/imageformats/qwebp.dll', 'plugins/imageformats/qico.dll',
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def include(name):
    package, _, relative = name.partition('/')
    if package.endswith('.dist-info'):
        return True
    if package == 'PySide6':
        return relative in QT_FILES or name.endswith('.py')
    if package in ('shiboken6', 'pymupdf', 'fontTools'):
        return name.endswith(('.py', '.pyd', '.dll', '.txt', '.json', '.otf'))
    return False

def build():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    if not (CACHE / PY_ZIP).exists():
        urllib.request.urlretrieve('https://www.python.org/ftp/python/3.12.10/' + PY_ZIP, CACHE / PY_ZIP)
    if not all((CACHE / w).exists() for w in WHEELS):
        requirements = [name.split('-')[0]+'=='+name.split('-')[1] for name in WHEELS]
        subprocess.run([sys.executable, '-m', 'pip', 'download', '--dest', str(CACHE),
                        '--only-binary=:all:', '--no-deps', '--platform', 'win_amd64',
                        '--python-version', '312', *requirements], check=True)
    for name, expected in {PY_ZIP: '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3', **WHEELS}.items():
        if digest(CACHE / name) != expected:
            raise ValueError('Unexpected SHA256 for ' + name)
    if APP.exists():
        shutil.rmtree(APP)
    RT.mkdir(parents=True)
    for name in ('main.py', 'pdf_engine.py', 'image_insert.py', 'LICENSE.txt', 'SOURCE_CODE_URL.txt'):
        shutil.copyfile(ROOT / name, APP / name)
    for directory in ('assets','legal'):
        shutil.copytree(ROOT / directory, APP / directory)
    with zipfile.ZipFile(CACHE / PY_ZIP) as z:
        z.extractall(RT)
    (RT / 'python312._pth').write_bytes(b'python312.zip\r\n.\r\n..\r\n')
    shutil.copyfile(ROOT / 'tools' / 'start_app.py', RT / 'start_app.py')
    notices = APP / 'legal' / 'third_party_collected'
    notices.mkdir(exist_ok=True)
    shutil.copyfile(RT / 'LICENSE.txt', notices / 'Python-3.12.10__LICENSE.txt')
    for wheel in WHEELS:
        with zipfile.ZipFile(CACHE / wheel) as z:
            for name in z.namelist():
                if include(name):
                    z.extract(name, RT)
                    if '.dist-info/' in name and ('license' in name.lower() or 'copying' in name.lower()):
                        shutil.copyfile(RT / name, notices / (wheel.split('-')[0]+'__'+Path(name).name))
    for name in QT_FILES:
        if not (RT / 'PySide6' / name).is_file():
            raise FileNotFoundError(name)
    for f in (RT / 'shiboken6').glob('msvcp140*.dll'):
        shutil.copyfile(f, RT / f.name)
    (APP / 'legal' / 'BUILD_DEPENDENCY_INVENTORY.txt').write_text(
        '\n'.join([PY_ZIP,*WHEELS,'NSIS 3 (installer and launcher)'])+'\n', encoding='utf-8')
    for nsi in ('launcher.nsi','QuickPDFEdit_V2.10.nsi'):
        subprocess.run(['makensis',str(ROOT / 'installer' / nsi)],check=True)
    setup = OUT / 'QuickPDFEdit_by_HTCONG_Setup_v2.10.exe'
    (OUT / (setup.stem+'_SHA256.txt')).write_text(digest(setup)+'  '+setup.name+'\n', encoding='ascii')

if __name__ == '__main__':
    build()
