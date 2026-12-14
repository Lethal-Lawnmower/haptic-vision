#!/bin/sh
# Builds haptic_vision.dll for 64-bit and 32-bit Windows games, with mingw-w64. Output: native/build/
set -e
cd "$(dirname "$0")"
for kind in x64:x86_64 x86:i686; do
	out="build/${kind%%:*}"
	tool="${kind##*:}-w64-mingw32-g++"
	mkdir -p "$out"
	"$tool" -std=c++17 -O2 -msse2 -mfpmath=sse -static -s -Wall -Wextra -DNOMINMAX -DUNICODE -D_UNICODE -shared \
		effects.cpp pad_output.cpp haptic_vision.cpp -o "$out/haptic_vision.dll" -lole32 -luuid -lsetupapi
	"$tool" -std=c++17 -O2 -static -s -Wall -Wextra try_it.cpp -o "$out/try_it.exe"
	echo "built $out"
done
