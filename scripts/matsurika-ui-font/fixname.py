import sys
from fontTools.ttLib import TTFont
p, fam, ps = sys.argv[1:4]
f = TTFont(p)
n = f['name']
n.names = []
rec = {1: fam, 2: 'Regular', 3: ps + ';1.000', 4: fam, 5: 'Version 1.000', 6: ps}
for pid, eid, lid in ((3, 1, 0x409), (1, 0, 0)):
    for i, v in rec.items():
        n.setName(v, i, pid, eid, lid)
f['head'].fontRevision = 1.0
f['OS/2'].usWeightClass = 400
f['OS/2'].fsSelection = 0x40 | (f['OS/2'].fsSelection & 0x80)
f['head'].macStyle = 0
f.save(p)
print(p, [ (r.nameID, str(r)) for r in f['name'].names if r.platformID == 3])
