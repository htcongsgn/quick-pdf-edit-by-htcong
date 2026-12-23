# Third-party source availability — V2.10

Quick PDF Edit by HTCONG V2.10 is intended to be distributed as an AGPL-3.0-only open-source application.

Keep the following exact source references with the V2.10 release. For strongest long-term compliance, mirror the relevant source archives as release assets or in durable storage you control.

## PyMuPDF / MuPDF
- Binary dependency pinned by this project: `PyMuPDF==1.28.2`
- Licensing: AGPLv3 or commercial; this project uses the AGPLv3 route.
- Project: https://github.com/pymupdf/PyMuPDF
- Licensing: https://pymupdf.io/licensing

## PySide6 / Qt for Python
- Pinned: `PySide6==6.11.2`
- Official source package: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.2-src/
- Official source archive filename: `pyside-setup-everywhere-src-6.11.2.tar.xz` or `.zip`
- Official published SHA-256 for the tar.xz: `cba47efbaad1bedd529725cbc14e21f156c7a19366f07b3edfbb076ffd7afdf8`
- Qt 6.11.2 source packages: https://www.qt.io/development/offline-installers

## fontTools
- Pinned: `fonttools==4.66.0`
- Source: https://github.com/fonttools/fonttools

## PyInstaller
- Build dependency pinned: `pyinstaller==6.22.3`
- Source: https://github.com/pyinstaller/pyinstaller
- License: https://pyinstaller.org/en/stable/license.html

## Python runtime
The packaged application contains a Python runtime from the Python installation used by the builder. Record the exact Python version printed by `BUILD_INSTALLER.bat` and retain the corresponding source release from:
https://www.python.org/downloads/source/

## Practical release rule
Do not delete the source/tag for a binary release while that binary remains distributed. Keep the exact app source, build scripts, pinned dependency versions, notices, and source references together with the release.

## Embedded Windows build

- CPython 3.12.10 source and Windows embedded runtime are available at https://www.python.org/ftp/python/3.12.10/
- NSIS 3.11 source is available at https://sourceforge.net/projects/nsis/files/NSIS%203/3.11/
- See tools/build_embedded.py for Windows wheel names and SHA-256 values.
