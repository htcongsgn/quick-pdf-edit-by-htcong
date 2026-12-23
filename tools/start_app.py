"""Bootstrap the standalone Windows x64 build."""
import ctypes
import os
from pathlib import Path
import sys
import traceback

runtime = Path(__file__).resolve().parent
try:
    sys.stdout = sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    dirs = [runtime / folder for folder in ('PySide6', 'shiboken6', 'pymupdf')]
    dll_dirs = [os.add_dll_directory(str(d)) for d in dirs]
    os.environ['QT_PLUGIN_PATH'] = str(runtime / 'PySide6' / 'plugins')
    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = str(runtime / 'PySide6' / 'plugins' / 'platforms')
    import main
    main.main()
except Exception:
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), 'Quick PDF Edit — Startup error', 16)
    sys.exit(1)
