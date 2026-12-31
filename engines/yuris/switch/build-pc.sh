#!/bin/bash
# Test build for a Linux PC: libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libfreetype-dev. Usage: build-pc.sh OUTPUT
cd "$(dirname "$0")/src" && g++ -std=c++17 -O2 -g -Wall -Wextra main.cpp -o "$1" $(sdl2-config --cflags --libs) \
    $(pkg-config --cflags --libs freetype2) -lSDL2_image -lSDL2_mixer -lpthread
