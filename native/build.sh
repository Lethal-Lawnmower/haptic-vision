#!/bin/sh
# Builds the library for Windows (64-bit and 32-bit, with mingw-w64) and Linux (64-bit). Output: native/build/
#   ./build.sh            everything
#   ./build.sh linux      only Linux; or: windows
# For a Linux library that also runs on older systems, set SYSROOT to a folder with an older Debian's development
# files (see guide.md); clang and lld then build against those. Without it, it needs a Linux as new as this one.
set -e
cd "$(dirname "$0")"
COMMON="engine.cpp effects.cpp library.cpp controls.cpp steam_pad.cpp haptic_vision.cpp"
FLAGS="-std=c++17 -O2 -Wall -Wextra"

windows() {
	for kind in x64:x86_64 x86:i686; do
		out="build/windows-${kind%%:*}"
		tool="${kind##*:}-w64-mingw32-g++"
		mkdir -p "$out"
		extra=""
		# 32-bit games may call with a stack that SSE code cannot use as it is.
		[ "$kind" = x86:i686 ] && extra="-msse2 -mfpmath=sse -mstackrealign"
		"$tool" $FLAGS $extra -static -s -DNOMINMAX -DUNICODE -D_UNICODE -shared \
			$COMMON pad_output_windows.cpp controls_windows.cpp -o "$out/haptic_vision.dll" \
			-Wl,--out-implib,"$out/haptic_vision.lib" -lole32 -luuid -lsetupapi -lhid
		"$tool" $FLAGS -static -s try_it.cpp "$out/haptic_vision.lib" -o "$out/try_it.exe"
		echo "built $out"
	done
}

linux() {
	out=build/linux-x64
	mkdir -p "$out"
	if [ -n "$SYSROOT" ]; then
		tool="clang++ --target=x86_64-linux-gnu --sysroot=$SYSROOT --gcc-toolchain=$SYSROOT/usr -fuse-ld=lld"
	else
		tool=g++
	fi
	$tool $FLAGS -fPIC -fvisibility=hidden -static-libstdc++ -static-libgcc -s -pthread -shared \
		$COMMON pad_output_linux.cpp controls_linux.cpp -o "$out/libhaptic_vision.so" \
		-Wl,-soname,libhaptic_vision.so,-z,nodelete,-z,defs,--version-script=exports.map -ldl
	$tool $FLAGS -static-libstdc++ -static-libgcc -s -pthread try_it.cpp -o "$out/try_it" \
		-L"$out" -lhaptic_vision "-Wl,-rpath,\$ORIGIN"
	echo "built $out"
}

case "${1:-all}" in
	windows) windows ;;
	linux) linux ;;
	all) windows; linux ;;
	*) echo "usage: $0 [windows|linux]"; exit 1 ;;
esac
