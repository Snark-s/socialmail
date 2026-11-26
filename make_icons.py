# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
from PIL import Image,ImageDraw
import struct,io

assets=Path(__file__).resolve().parent/'assets'
im=Image.open(assets/'icon.webp').convert('RGBA')
sizes=(16,24,32,40,48,64,128,256)
def small_icon(size):
    # Optical size variant: a bold ivory envelope on a deep teal tile.
    n=size*4
    tile=Image.new('RGBA',(n,n),(0,0,0,0));d=ImageDraw.Draw(tile)
    def p(v):return round(v*n/16)
    d.rounded_rectangle((p(.5),p(.5),p(15.5),p(15.5)),radius=p(3),fill='#174b55')
    d.rounded_rectangle((p(2.7),p(4.6),p(13.3),p(11.8)),radius=p(.8),fill='#fff0cc')
    d.line([(p(3),p(5)),(p(8),p(8.7)),(p(13),p(5))],fill='#174b55',width=max(4,p(1)),joint='curve')
    return tile.resize((size,size),Image.Resampling.LANCZOS)
def main():
    blobs=[]
    for size in sizes:
        path=assets/f'icon_{size}.png'
        if size<=32:small_icon(size).save(path)
        elif not path.exists():im.resize((size,size),Image.Resampling.LANCZOS).save(path)
        # Existing large versions remain byte-for-byte unchanged.
        blobs.append((size,path.read_bytes()))
    offset=6+16*len(blobs);entries=[];data=[]
    for size,blob in blobs:
        entries.append(struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(blob),offset))
        data.append(blob);offset+=len(blob)
    (assets/'socialmail.ico').write_bytes(struct.pack('<HHH',0,1,len(blobs))+b''.join(entries)+b''.join(data))
    with Image.open(assets/'socialmail.ico') as ico:
        assert set(ico.ico.sizes())=={(s,s) for s in sizes}
        for s in sizes:
            assert ico.ico.getimage((s,s)).convert('RGBA').tobytes()==Image.open(assets/f'icon_{s}.png').convert('RGBA').tobytes()
    print('ICO: all eight optical sizes verified; large PNGs preserved.')
if __name__=='__main__':main()
