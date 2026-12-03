"""Blank every absolute path stored in a .blend (packed-image source paths, appended-data library references, file
browser folders) so the file carries nothing of the machine it was made on. Image paths become //textures/<name>.
Bytes inside embedded PNG/JPEG streams (the packed textures) are never touched.
usage: python -I patch_private.py in.blend out_uncompressed.blend"""
import sys, io, re
import zstandard

src, dst = sys.argv[1:3]
b = open(src, 'rb').read()
if b[:4] == b'\x28\xb5\x2f\xfd':
    b = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(b), read_across_frames=True).read()
assert b[:7] == b'BLENDER', 'not a blend file'

# spans of embedded images: PNG signature .. IEND chunk, JPEG SOI .. EOI
spans = []
for m in re.finditer(rb'\x89PNG\r\n\x1a\n', b):
    e = b.find(b'IEND\xaeB`\x82', m.start())
    if e > 0:
        spans.append((m.start(), e + 8))
for m in re.finditer(rb'\xff\xd8\xff[\xe0-\xef]', b):
    e = b.find(b'\xff\xd9', m.start())
    if e > 0:
        spans.append((m.start(), e + 2))
spans.sort()
starts = [s for s, _ in spans]


def inside(i):
    import bisect
    k = bisect.bisect_right(starts, i) - 1
    return k >= 0 and spans[k][0] <= i < spans[k][1]


# a real path: drive letter, at least two separators, printable characters, ended by NUL
rx = re.compile(rb'(?<![\x21-\x7e])[A-Za-z]:[\\/][^\x00-\x1f\x7f\\/]{1,255}[\\/][^\x00-\x1f\x7f]{1,900}?(?=\x00)')
b = bytearray(b)
n_img = n_other = skipped = 0
for m in list(rx.finditer(b)):
    if inside(m.start()):
        skipped += 1
        continue
    s = m.group(0)
    name = re.split(rb'[\\/]', s)[-1]
    if re.search(rb'\.(png|jpe?g|tga|tiff?|exr|hdr|bmp|webp)$', name, re.I):
        new = b'//textures/' + name
        n_img += 1
    else:
        new = b''
        n_other += 1
    new = new[:len(s)]
    b[m.start():m.end()] = new + b'\x00' * (len(s) - len(new))
open(dst, 'wb').write(bytes(b))
print('PATCHED images', n_img, 'other', n_other, 'inside textures (left alone)', skipped, 'embedded images', len(spans))
