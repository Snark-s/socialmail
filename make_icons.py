# SPDX-License-Identifier: MPL-2.0
from pathlib import Path
from PIL import Image
assets=Path(__file__).resolve().parent/'assets'
im=Image.open(assets/'icon.webp').convert('RGBA')
sizes=(16,24,32,40,48,64,128,256)
for size in sizes:
    im.resize((size,size),Image.Resampling.LANCZOS).save(assets/f'icon_{size}.png')
im.resize((256,256),Image.Resampling.LANCZOS).save(assets/'socialmail.ico',sizes=[(s,s) for s in sizes])
with Image.open(assets/'socialmail.ico') as ico:
    assert set(ico.ico.sizes())=={(s,s) for s in sizes}
print('ICO sizes:',sizes)
