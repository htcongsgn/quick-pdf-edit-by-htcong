from __future__ import annotations

import importlib.metadata as md
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "legal" / "third_party_collected"
DEST.mkdir(parents=True, exist_ok=True)

TARGETS = [
    "PyMuPDF",
    "PySide6",
    "PySide6_Essentials",
    "PySide6_Addons",
    "shiboken6",
    "fonttools",
    "pyinstaller",
]

LICENSE_WORDS = ("license", "copying", "notice", "copyright")


def safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in name)


def copy_dist_licenses(dist_name: str):
    try:
        dist = md.distribution(dist_name)
    except md.PackageNotFoundError:
        return None
    copied = []
    prefix = safe(f"{dist.metadata.get('Name', dist_name)}-{dist.version}")
    for f in dist.files or []:
        lower = str(f).lower()
        basename = Path(str(f)).name.lower()
        if not any(word in basename for word in LICENSE_WORDS):
            continue
        # Ignore large unrelated docs; keep license/notice-like files.
        try:
            src = Path(dist.locate_file(f))
            if not src.is_file() or src.stat().st_size > 2_000_000:
                continue
            dst = DEST / f"{prefix}__{safe(Path(str(f)).name)}"
            shutil.copy2(src, dst)
            copied.append(dst.name)
        except Exception:
            pass
    return dist.version, copied


inventory = []
for name in TARGETS:
    result = copy_dist_licenses(name)
    if result:
        version, copied = result
        inventory.append(f"{name}=={version}")
        for f in copied:
            inventory.append(f"  license: {f}")

# Collect Python runtime license when available.
py_candidates = [
    Path(sys.base_prefix) / "LICENSE.txt",
    Path(sys.base_prefix) / "LICENSE",
    Path(sys.prefix) / "LICENSE.txt",
    Path(sys.prefix) / "LICENSE",
    Path(sys.executable).resolve().parent / "LICENSE.txt",
]
for p in py_candidates:
    if p.is_file():
        dst = DEST / f"Python-{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}__LICENSE.txt"
        shutil.copy2(p, dst)
        inventory.append(f"Python=={sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
        inventory.append(f"  license: {dst.name}")
        break
else:
    inventory.append(f"Python=={sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    inventory.append("  license file: NOT FOUND automatically; verify manually before public release")

(ROOT / "legal" / "BUILD_DEPENDENCY_INVENTORY.txt").write_text("\n".join(inventory) + "\n", encoding="utf-8")
print("Collected third-party notices/licenses into:", DEST)
print("\n".join(inventory))
