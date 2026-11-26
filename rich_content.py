# SPDX-License-Identifier: MPL-2.0
"""Signed, ordered document blocks. No HTML or external image auto-loading."""
import base64, io, html
from PIL import Image,ImageOps

IMAGE_TOTAL=2*1024*1024
EVENT_LIMIT=4*1024*1024
MAIL_LIMIT=10*1024*1024
TEXT_LIMIT=12000
TYPES=('paragraph','heading','quote','list','image','link','image_url')

def https(url):
    from urllib.parse import urlsplit
    if not isinstance(url,str) or len(url)>2048 or any(c.isspace() for c in url):return False
    try:
        p=urlsplit(url)
        return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password
    except ValueError:return False

def image_bytes(block):
    data=base64.b64decode(block['data'],validate=True)
    if not data or len(data)>IMAGE_TOTAL:raise ValueError('Изображение слишком большое.')
    return data

def encode_image(source):
    im=Image.open(source) if not isinstance(source,Image.Image) else source
    if im.width*im.height>40000000:raise ValueError('Слишком большое исходное изображение.')
    im=ImageOps.exif_transpose(im)
    im.thumbnail((1600,1600),Image.Resampling.LANCZOS)
    if 'A' in im.getbands() or 'transparency' in im.info:
        im=im.convert('RGBA');mime='image/png'
    else:
        im=im.convert('RGB');mime='image/jpeg'
    while True:
        out=io.BytesIO()
        im.save(out,format='PNG' if mime=='image/png' else 'JPEG',**({'optimize':True} if mime=='image/png' else {'quality':86,'optimize':True}))
        data=out.getvalue()
        if len(data)<=IMAGE_TOTAL:break
        if max(im.size)<=320:raise ValueError('Изображение не удалось уменьшить.')
        im.thumbnail((int(im.width*.75),int(im.height*.75)),Image.Resampling.LANCZOS)
    return {'type':'image','mime':mime,'data':base64.b64encode(data).decode('ascii'),'caption':''}

def validate(blocks):
    if not isinstance(blocks,list) or not 1<=len(blocks)<=100:raise ValueError('Неверное количество блоков.')
    total=0;text_count=0
    for b in blocks:
        if not isinstance(b,dict):raise ValueError('Неверный блок.')
        kind=b.get('type')
        if kind in ('paragraph','heading','quote','list'):
            if set(b)!={'type','text'} or not isinstance(b['text'],str):raise ValueError('Неверный текстовый блок.')
            text_count+=len(b['text'])
        elif kind in ('link','image_url'):
            if set(b)!={'type','url','caption'} or not https(b['url']) or not isinstance(b['caption'],str):raise ValueError('Разрешены только корректные HTTPS-ссылки.')
            text_count+=len(b['caption'])
        elif kind=='image':
            if set(b)!={'type','mime','data','caption'} or b['mime'] not in ('image/jpeg','image/png') or not isinstance(b['caption'],str) or not isinstance(b['data'],str):raise ValueError('Неверный блок изображения.')
            data=image_bytes(b);total+=len(data);text_count+=len(b['caption'])
            if total>IMAGE_TOTAL:raise ValueError('Суммарный размер изображений больше 2 МБ. Уменьши количество или размер картинок.')
            with Image.open(io.BytesIO(data)) as im:
                if im.format!=('JPEG' if b['mime']=='image/jpeg' else 'PNG') or im.width>1600 or im.height>1600:raise ValueError('Недопустимый формат или размер изображения.')
                im.verify()
        else:raise ValueError('Неизвестный блок.')
    if text_count>TEXT_LIMIT:raise ValueError('Текст публикации слишком длинный.')

def plain_text(blocks):
    out=[]
    for b in blocks:
        k=b['type']
        if k=='image':out.append('[Изображение] '+b['caption'])
        elif k in ('link','image_url'):out.append((b['caption']+' ' if b['caption'] else '')+b['url'])
        elif k=='list':out.append('\n'.join('• '+line for line in b['text'].splitlines() if line.strip()))
        else:out.append(b['text'])
    return '\n\n'.join(out)

def payload(blocks):
    validate(blocks)
    if not any(b.get('text','').strip() or b['type'] in ('image','image_url','link') for b in blocks):raise ValueError('Добавь текст или изображение.')
    if all(b['type']=='paragraph' for b in blocks):return {'text':'\n\n'.join(b['text'] for b in blocks),'media':[]}
    return {'text':plain_text(blocks),'media':[],'blocks':blocks}

def mail_html(blocks,event_id):
    out=[];images=[]
    for i,b in enumerate(blocks):
        k=b['type']
        if k=='image':
            cid=f'{event_id}.{i}@socialmail.local'
            out.append(f'<p><img src="cid:{cid}" alt="" style="max-width:100%;height:auto"></p>')
            images.append((cid,b['mime'],image_bytes(b)))
        elif k in ('link','image_url'):
            u=html.escape(b['url'],quote=True);out.append(f'<p><a href="{u}">{html.escape(b["caption"] or b["url"])}</a></p>')
            continue
        elif k=='list':
            out.append('<ul>'+''.join('<li>'+html.escape(x)+'</li>' for x in b['text'].splitlines() if x.strip())+'</ul>');continue
        else:
            tag={'paragraph':'p','heading':'h2','quote':'blockquote'}[k]
            out.append(f'<{tag}>'+html.escape(b['text']).replace('\n','<br>')+f'</{tag}>');continue
        if b['caption']:out.append('<p><em>'+html.escape(b['caption'])+'</em></p>')
    return '<html><body>'+''.join(out)+'</body></html>',images
