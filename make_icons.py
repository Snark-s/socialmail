# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
from PIL import Image,ImageDraw
import struct,io

assets=Path(__file__).resolve().parent/'assets'
im=Image.open(assets/'icon.webp').convert('RGBA')
sizes=(16,24,32,40,48,64,128,256)
def small_icon(size):
    # Optical mark: two people joined by a single envelope.
    n=size*8
    tile=Image.new('RGBA',(n,n),(0,0,0,0));d=ImageDraw.Draw(tile)
    def p(v):return round(v*n/16)
    def rect(x,y,X,Y):return (p(x),p(y),p(X),p(Y))
    teal='#174b55';ivory='#fff0cc';gold='#e8b85c'
    d.rounded_rectangle(rect(.3,.3,15.7,15.7),radius=p(3),fill=teal)
    for x,color in ((4.9,ivory),(11.1,gold)):
        d.ellipse(rect(x-1.65,1.9,x+1.65,5.2),fill=color)
        d.rounded_rectangle(rect(x-2.35,5.8,x+2.35,9.4),radius=p(1.65),fill=color)
    d.rounded_rectangle(rect(1.85,7.65,14.15,14.05),radius=p(.85),fill=teal)
    d.rounded_rectangle(rect(2.65,8.4,13.35,13.25),radius=p(.55),fill=ivory)
    d.line([(p(2.95),p(8.7)),(p(8),p(11.25)),(p(13.05),p(8.7))],fill=teal,width=p(.95),joint='curve')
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
