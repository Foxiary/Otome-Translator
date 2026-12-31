#!/usr/bin/env python3
"""Makes the 256x256 icon of the home menu from the game's own title pictures: icon.py ROMFS OUT.jpg"""
import sys

from PIL import Image

s = sys.argv[1] + '/s/title/'
back = Image.open(s + 'back.png').convert('RGB')
i = back.crop((570, 0, 930, 360)).resize((256, 256), Image.LANCZOS)
logo = back.crop((44, 76, 580, 246)).resize((256, 81), Image.LANCZOS)   # the name of the game, along the lower edge
fade = Image.new('L', logo.size, 255)
for y in range(14):
    fade.paste(y * 255 // 14, (0, y, 256, y + 1))
i.paste(logo, (0, 256 - logo.height), fade)
i.save(sys.argv[2], quality=92, subsampling=0)
