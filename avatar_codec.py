# SPDX-License-Identifier: MPL-2.0
"""Small, self-contained avatar JPEG. Never fetches remote URLs."""
import io,base64
from PIL import Image,ImageOps

def encode(source):
    with Image.open(source) as im:
        if im.width*im.height>40000000:raise ValueError('Изображение слишком большое.')
        im=ImageOps.fit(ImageOps.exif_transpose(im).convert('RGB'),(160,160),Image.Resampling.LANCZOS)
        out=io.BytesIO();im.save(out,format='JPEG',quality=84,optimize=True)
        return base64.b64encode(out.getvalue()).decode('ascii')

def decode(value):
    if not isinstance(value,str) or len(value)>40000:raise ValueError('Недопустимый размер аватара.')
    raw=base64.b64decode(value,validate=True)
    with Image.open(io.BytesIO(raw)) as im:
        if im.format!='JPEG' or im.size!=(160,160):raise ValueError('Неверный формат аватара.')
        im.load();return im.convert('RGB')

def validate(p):
    if set(p)!={'image','revision'} or type(p['revision']) is not int or not 1<=p['revision']<=9007199254740991:raise ValueError('Неверная версия аватара.')
    if not isinstance(p['image'],str):raise ValueError('Неверный аватар.')
    if p['image']:decode(p['image'])
