#!/usr/bin/env bash
# Build the tester app into dist/<system>/, with the game library, Prism and Steam Audio beside it, and every licence
# that comes with them.
#   tools/build_tester.sh            for Linux, with .venv
#   tools/build_tester.sh windows    for Windows, on Linux: Windows Python under Wine (see WINE_PYTHON below)
# Prism and Steam Audio are not in the repository; point at your copies:
#   PRISM_LIBRARY   libprism.so, or the release's prism.dll (0.18.3 was used)
#                   default for Linux: ~/.local/share/haptic-vision/libprism.so
#   PRISM_SOURCE    Prism's release or source folder, for its LICENSE (if any), NOTICE and LICENSES
#   PHONON_LIBRARY  libphonon.so or phonon.dll (4.8.1 was used)
#                   default for Linux: ~/.local/share/haptic-vision/libphonon.so
#   PHONON_SOURCE   Steam Audio's SDK folder, for LICENSE.md and THIRDPARTY.md
# Without its *_SOURCE a library is left out, because it may not be shared without its licence. The app works
# without either: no spoken prompts (they are still written in Results), and the height hum is not placed in 3D.
#   WINE_PYTHON     for windows: Windows Python inside WINEPREFIX, with numpy PySide6-Essentials sounddevice
#                   soundfile mido pyusb pyinstaller installed. Default C:\py313\python.exe
set -euo pipefail
cd "$(dirname "$0")/.."
target=${1:-linux}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
licences=$work/licences
mkdir -p "$licences"
spdx=/usr/share/licenses/spdx

case $target in
linux)
    run() { "$PWD/.venv/bin/python" "$@"; }
    ./native/build.sh linux >/dev/null
    export HV_LIBRARY=$PWD/native/build/linux-x64/libhaptic_vision.so
    prism=${PRISM_LIBRARY:-$HOME/.local/share/haptic-vision/libprism.so}
    phonon=${PHONON_LIBRARY:-$HOME/.local/share/haptic-vision/libphonon.so}
    ;;
windows)
    export WINEDEBUG=-all
    windows_python=${WINE_PYTHON:-'C:\py313\python.exe'}
    run() { wine "$windows_python" "$@"; }
    ./native/build.sh windows >/dev/null
    export HV_LIBRARY=$PWD/native/build/windows-x64/haptic_vision.dll
    prism=${PRISM_LIBRARY:-}
    phonon=${PHONON_LIBRARY:-}
    ;;
*)
    echo "Say linux or windows." >&2
    exit 1
    ;;
esac
# Where that Python keeps its packages, as a path this shell can read.
site=$(run -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' | tr -d '\r')
[[ $target == windows ]] && site=$(winepath -u "$site")

cp -r native/licenses "$licences/haptic-vision-library"

if [[ -n ${PRISM_SOURCE:-} && -f $prism ]]; then
    export HV_PRISM=$prism
    mkdir -p "$licences/prism"
    for part in LICENSE NOTICE LICENSES; do
        [[ -e $PRISM_SOURCE/$part ]] && cp -r "$PRISM_SOURCE/$part" "$licences/prism/"
    done
    [[ -e $PRISM_SOURCE/LICENSE ]] || cp "$spdx/MPL-2.0.txt" "$licences/prism/LICENSE-MPL-2.0.txt"
else
    echo "Prism left out: set PRISM_SOURCE (and for Windows PRISM_LIBRARY) to include it." >&2
fi

if [[ -n ${PHONON_SOURCE:-} && -f $phonon ]]; then
    export HV_PHONON=$phonon
    mkdir -p "$licences/steam-audio"
    cp "$PHONON_SOURCE"/LICENSE.md "$PHONON_SOURCE"/THIRDPARTY.md "$licences/steam-audio/"
else
    echo "Steam Audio left out: set PHONON_SOURCE (and for Windows PHONON_LIBRARY) to include it." >&2
fi

# Python packages carried inside the app, with their own licence files where the package ships them.
for package in numpy sounddevice soundfile mido pyusb cffi pycparser shiboken6 pyside6_essentials; do
    found=$(ls -d "$site"/${package}-*.dist-info 2>/dev/null | head -1 || true)
    [[ -n $found ]] || continue
    mkdir -p "$licences/python/$package"
    find "$found" \( -iname '*licen*' -o -iname 'copying*' -o -iname '*.spdx' \) -type f -exec cp {} "$licences/python/$package/" \;
done
cp "$site/_soundfile_data/COPYING" "$licences/python/soundfile/libsndfile-COPYING" 2>/dev/null || true
cp "$spdx/LGPL-3.0-only.txt" "$licences/python/pyside6_essentials/Qt-and-PySide-LGPL-3.0.txt"
if [[ $target == windows ]]; then  # the PortAudio inside sounddevice's Windows package (MIT)
    mkdir -p "$licences/portaudio"
    find "$site/_sounddevice_data" -iname '*licen*' -type f -exec cp {} "$licences/portaudio/" \; 2>/dev/null || true
fi

export HV_LICENCES=$licences
out=dist/$target
rm -rf "$out"
run -m PyInstaller --noconfirm --clean --log-level WARN --distpath "$out" --workpath "$work/build" tools/tester.spec
# Where people look first: the instructions and the licences beside the program, not inside _internal.
app="$out/Haptic Vision Tester"
cp tools/tester-README.txt "$app/README.txt"
cp LICENSE "$app/LICENSE.txt"
cp -r "$licences" "$app/licences"
version=$(git describe --tags --always 2>/dev/null || echo local)
zip="Haptic-Vision-Tester-$target-$version.zip"
(cd "$out" && "$OLDPWD/.venv/bin/python" -m zipfile -c "$zip" "Haptic Vision Tester")
echo "$out/$zip"
