#!/bin/bash
# In Linux/WSL: builds the program and the two file system pictures. Usage: make-nsp.sh ROMFS_DIR ICON.jpg BUILD_DIR
# Then, wherever pycryptodome and prod.keys are: python pack_nsp.py --build BUILD_DIR --romfs-image BUILD_DIR/romfs.bin ...
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; T=/opt/devkitpro/tools/bin; W="$HOME/.cache/monochrome-nx"
bash "$HERE/build-switch.sh" "$W" > "$W.log" 2>&1 || { grep -E "error|undefined" "$W.log"; exit 1; }
mkdir -p "$W/control" "$W/romfs" "$3"
cp "$W/control.nacp" "$W/control/control.nacp"
printf '\x01\x00\x00\x00' | dd of="$W/control/control.nacp" bs=1 seek=$((0x302C)) conv=notrunc status=none   # one language
cp "$2" "$W/control/icon_AmericanEnglish.dat"
$T/build_romfs "$W/control" "$W/control.bin" > /dev/null
rsync -a --delete --size-only --exclude story.txt --exclude lists.txt "$1/" "$W/romfs/"   # only this script's own copy
cp "$1/story.txt" "$1/lists.txt" "$W/romfs/"
$T/build_romfs "$W/romfs" "$W/romfs.bin" > /dev/null
mkdir -p "$3/exefs"
cp "$W/exefs/main" "$W/exefs/main.npdm" "$3/exefs/"
cp "$W/control.nacp" "$W/control.bin" "$W/romfs.bin" "$3/"
ls -la "$3"
