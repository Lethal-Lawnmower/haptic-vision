# PyInstaller recipe for the tester app. Run through tools/build_tester.sh, which sets the paths below.
# One folder rather than one file: it starts faster and is less often mistaken for a virus on Windows.

import os
from pathlib import Path

ROOT = Path(SPECPATH).parent
WINDOWS = os.name == "nt"
extra = [
    (str(ROOT / "haptics.toml"), "."),
    (str(ROOT / "ideas.toml"), "."),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "tools" / "tester-README.txt"), "."),
    *[(str(song), "songs") for song in sorted((ROOT / "songs").glob("*.txt"))],
]
binaries = [(os.environ["HV_LIBRARY"], ".")]
for name in ("HV_PRISM", "HV_PHONON"):  # optional: speech and 3D sound
    if os.environ.get(name):
        binaries.append((os.environ[name], "."))
licences = Path(os.environ["HV_LICENCES"])  # gathered by build_tester.sh
for path in licences.rglob("*"):
    if path.is_file():
        extra.append((str(path), str(Path("licences") / path.parent.relative_to(licences))))

analysis = Analysis(
    [str(ROOT / "tools" / "tester_start.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=extra,
    hiddenimports=["sounddevice", "soundfile"],
    excludes=["tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql"],
)
program = PYZ(analysis.pure)
app = EXE(
    program,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Haptic Vision Tester",
    console=False,
)
COLLECT(app, analysis.binaries, analysis.datas, name="Haptic Vision Tester")
