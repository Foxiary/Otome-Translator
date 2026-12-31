#!/bin/bash
# Builds the console program. Needs devkitPro (devkitA64, libnx, switch-sdl2 and friends) in /opt/devkitpro.
# Usage: build-switch.sh WORKDIR [selftest]   -> WORKDIR/main.elf, exefs/main, exefs/main.npdm, control.nacp
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; OUT="$1"; DKP=/opt/devkitpro; P=$DKP/portlibs/switch
export DEVKITPRO=$DKP PATH=$DKP/devkitA64/bin:$DKP/tools/bin:$PATH
mkdir -p "$OUT/exefs"
ARCH="-march=armv8-a+crc+crypto -mtune=cortex-a57 -mtp=soft -fPIE"
PC="$P/bin/aarch64-none-elf-pkg-config"
aarch64-none-elf-g++ $ARCH -std=gnu++17 -O2 -g -Wall -ffunction-sections -D__SWITCH__ ${2:+-DSELFTEST} -I$DKP/libnx/include -I$P/include \
    $($PC --cflags sdl2 SDL2_image SDL2_mixer freetype2) -c "$HERE/src/main.cpp" -o "$OUT/main.o"
aarch64-none-elf-g++ -specs=$DKP/libnx/switch.specs -g $ARCH -Wl,-Map,"$OUT/main.map" "$OUT/main.o" -L$P/lib -L$DKP/libnx/lib \
    $($PC --libs --static SDL2_mixer SDL2_image sdl2 freetype2) -lnx -o "$OUT/main.elf"
python3 "$HERE/plain_cpu.py" "$OUT/main.elf"
elf2nso "$OUT/main.elf" "$OUT/exefs/main"
npdmtool "$HERE/npdm.json" "$OUT/exefs/main.npdm"
nacptool --create "Monochrome Wizard" "Dusk" "1.0.6" "$OUT/control.nacp" --titleid=0512d0c0e0000000
elf2nro "$OUT/main.elf" "$OUT/monochrome-test.nro" --nacp="$OUT/control.nacp"
ls -la "$OUT" "$OUT/exefs"
