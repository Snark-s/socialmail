# SPDX-License-Identifier: MPL-2.0
import base64, json, uuid, re
from datetime import datetime, timezone
from email.message import EmailMessage
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, formatdate
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature

MIME='application/vnd.socialmail.event+json' # experimental, not registered
KINDS={'follow','accept','unfollow','post','comment','relay','react','delete_post','delete_comment','history_request','address_move','friend_permission','friend_list_request','friend_list','avatar','profile','direct_message','mail_comment'}
LIMIT=65536
import rich_content as rich
import avatar_codec

def b64(b): return base64.b64encode(b).decode('ascii')
def unb(s): return base64.b64decode(s,validate=True)
def canonical(o): return json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
def address(s):
    s=s.strip().lower()
    if not re.fullmatch(r'[a-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[a-z0-9.-]+\.[a-z0-9-]+',s): raise ValueError('Нужен обычный email-адрес')
    return s

def new_key(): return b64(Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()))
def public(secret): return b64(Ed25519PrivateKey.from_private_bytes(unb(secret)).public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
def event(secret, author, kind, payload, target=None):
    e={'v':1,'id':str(uuid.uuid4()),'kind':kind,'author':address(author),'key':public(secret),'time':datetime.now(timezone.utc).isoformat(timespec='seconds'),'payload':payload}
    if target: e['target']=address(target)
    e['sig']=b64(Ed25519PrivateKey.from_private_bytes(unb(secret)).sign(canonical(e)))
    verify(e); return e

def verify(e, nested=False):
    if not isinstance(e,dict):raise ValueError('Неверный формат события')
    extended=e.get('kind')=='post' and isinstance(e.get('payload'),dict) and 'blocks' in e['payload']
    if len(canonical(e))>(rich.EVENT_LIMIT if extended else LIMIT):raise ValueError('Неверный размер события')
    if set(e)-{'v','id','kind','author','key','time','payload','target','sig'} or e['v']!=1 or e['kind'] not in KINDS: raise ValueError('Неверный формат')
    if str(uuid.UUID(e['id']))!=e['id'] or address(e['author'])!=e['author']: raise ValueError('Некорректное событие')
    if datetime.fromisoformat(e['time']).utcoffset() is None: raise ValueError('Нет часового пояса')
    p=e['payload']; k=e['kind']
    if not isinstance(p,dict): raise ValueError('Некорректные данные')
    if k in {'follow','accept','unfollow','comment','react','delete_comment','history_request','friend_permission','friend_list_request','friend_list','direct_message'}:
        if address(e['target'])!=e['target']: raise ValueError('Нет адресата')
    elif 'target' in e: raise ValueError('Лишний адресат')
    if k in {'follow','accept','unfollow','history_request','friend_list_request'} and p: raise ValueError('Лишние данные')
    if k in {'post','comment'}:
        if not isinstance(p['text'],str) or (not extended and len(p['text'])>12000):raise ValueError('Длина текста')
    if k=='post':
        if set(p)!=({'text','media','blocks'}|({'album'} if 'album' in p else set()) if extended else {'text','media'}) or not isinstance(p['media'],list) or len(p['media'])>10 or any(not isinstance(u,str) or not u.startswith('https://') or len(u)>2048 for u in p['media']): raise ValueError('Неверные медиа')
    if extended:
        rich.validate(p['blocks'])
        if 'album' in p and (not isinstance(p['album'],str) or not 1<=len(p['album'].strip())<=100 or p['album']!=p['album'].strip() or not any(b['type']=='image' for b in p['blocks'])):raise ValueError('Неверный фотоальбом.')
        if p['media'] or p['text']!=rich.plain_text(p['blocks']):raise ValueError('Текст не соответствует блокам.')
    if k in {'comment','react'}:
        if set(p)!=({'text','post','parent'} if k=='comment' else {'post','reaction'}): raise ValueError('Неверный ответ')
        uuid.UUID(p['post'])
        if k=='comment' and p['parent'] is not None: uuid.UUID(p['parent'])
        if k=='react' and p['reaction'] not in {'like','unlike'}: raise ValueError('Неизвестная реакция')
    if k=='mail_comment':
        if set(p)!={'post','text'} or str(uuid.UUID(p['post']))!=p['post'] or not isinstance(p['text'],str) or not 1<=len(p['text'].strip())<=12000:raise ValueError('Неверный почтовый комментарий.')
    if k=='profile':
        if set(p)!={'name','bio','revision'} or not isinstance(p['name'],str) or len(p['name'])>80 or not isinstance(p['bio'],str) or len(p['bio'])>2000 or type(p['revision']) is not int or not 1<=p['revision']<=9007199254740991:raise ValueError('Неверный профиль.')
    if k=='direct_message':
        if set(p)!={'text'} or not isinstance(p['text'],str) or not 1<=len(p['text'].strip())<=12000 or e['target']==e['author']:raise ValueError('Неверное личное сообщение.')
    if k=='avatar':avatar_codec.validate(p)
    if k=='friend_permission':
        if set(p)!={'allow'} or type(p['allow']) is not bool:raise ValueError('Неверное разрешение')
    if k=='friend_list':
        if nested or set(p)!={'permissions'} or not isinstance(p['permissions'],list) or len(p['permissions'])>50:raise ValueError('Неверный список друзей')
        seen=set()
        for grant in p['permissions']:
            verify(grant,True)
            if grant['kind']!='friend_permission' or not grant['payload']['allow'] or grant['target']!=e['author'] or grant['author'] in seen or grant['author'] in (e['author'],e['target']):raise ValueError('Неверное разрешение в списке')
            seen.add(grant['author'])
    if k=='address_move':
        if set(p)!={'previous'} or address(p['previous'])!=p['previous'] or p['previous']==e['author']:raise ValueError('Некорректная смена адреса')
    if k=='delete_post':
        if set(p)!={'post'} or str(uuid.UUID(p['post']))!=p['post']:raise ValueError('Неверный идентификатор публикации')
    if k=='delete_comment':
        if set(p)!={'post','comment'} or any(str(uuid.UUID(p[x]))!=p[x] for x in ('post','comment')):raise ValueError('Неверный идентификатор комментария')
    if k=='relay':
        if nested or set(p)!={'event'}: raise ValueError('Вложенная пересылка')
        verify(p['event'],True)
        if p['event']['kind'] not in {'comment','react','delete_comment'}: raise ValueError('Неверный посредник')
    unsigned={k:v for k,v in e.items() if k!='sig'}
    try: Ed25519PublicKey.from_public_bytes(unb(e['key'])).verify(unb(e['sig']),canonical(unsigned))
    except InvalidSignature as ex: raise ValueError('Подпись не совпадает') from ex
    return e

def message_id(event_id, author):
    return f"<{event_id}@{author.split('@')[1]}>"

def thread_subject(post_id):
    return 'Socialmail: post '+post_id

def mail(e,to,known=None):
    """RFC 5322 threading and RFC 9078 positive reaction projection.
    The signed event is authoritative; mail headers are presentation only.
    """
    verify(e); to=address(to); known=known or {}
    if e.get('target',to)!=to: raise ValueError('Неверный адресат')
    m=EmailMessage(policy=policy.SMTP); m['From']=e['author']; m['To']=to; m['Date']=formatdate(localtime=False); m['Message-ID']=message_id(e['id'],e['author']); m['Socialmail-Version']='1'
    k=e['kind']; p=e['payload']; inner=p['event'] if k=='relay' else e
    ik=inner['kind']; ip=inner['payload']; body=p.get('text','Служебное сообщение Socialmail.')
    m['Subject']=thread_subject(e['id']) if k=='post' else ('Re: '+thread_subject(ip['post']) if ik in {'comment','react'} else 'Socialmail: '+k)
    if k=='post':
        body+='\n'+'\n'.join(p['media'])+'\n\nДля отписки ответьте автору с темой Unsubscribe.'
        from urllib.parse import quote
        m['List-Unsubscribe']=f"<mailto:{quote(e['author'],safe='@')}?subject=Unsubscribe>"
    if ik in {'comment','react'}:
        root=message_id(ip['post'],inner['target']); refs=[root]
        parent=known.get(ip.get('parent'))
        if ik=='comment' and parent and parent['kind']=='comment' and parent['payload']['post']==ip['post']:
            refs.append(message_id(parent['id'],parent['author']))
        m['In-Reply-To']=refs[-1]; m['References']=' '.join(refs)
        if ik=='react': body='👍' if ip['reaction']=='like' else 'Реакция отозвана.'
        if k=='relay':
            body='Переслано автором публикации. Ответ от '+inner['author']+':\n\n'+(ip['text'] if ik=='comment' else body)
    if ik=='delete_post':body='Автор попросил удалить публикацию '+ip['post']+'.'
    elif ik=='delete_comment':body='Автор комментария попросил удалить свой комментарий '+ip['comment']+'.'
    elif k=='address_move':body='Socialmail: автор сменил почтовый адрес с '+p['previous']+' на '+e['author']+'. Проверьте цифровую подпись в клиенте.'
    elif k=='history_request':body='Читатель просит поделиться выбранными публикациями из архива. Это добровольно.'
    elif k=='mail_comment':body='Комментарий почтового читателя (без собственной цифровой подписи), переданный автором записи:\n\n'+p['text']
    elif k=='profile':body='Socialmail: '+p['name']+'\n'+p['bio']
    elif k=='direct_message':m.replace_header('Subject','Socialmail: личное сообщение');body=p['text']
    elif k=='avatar':body='Socialmail: обновление аватара профиля.'
    elif k=='friend_permission':body='Разрешение на показ адреса в списке друзей: '+('да' if p['allow'] else 'нет')+'.'
    elif k=='friend_list_request':body='Читатель просит показать разрешённый список друзей.'
    elif k=='friend_list':body='Список друзей, которым разрешено показывать адрес: '+', '.join(x['author'] for x in p['permissions'])
    m.set_content(body)
    if k=='post' and 'blocks' in p:
        rendered,images=rich.mail_html(p['blocks'],e['id'])
        m.add_alternative(rendered,subtype='html')
        part=m.get_payload()[-1]
        for cid,mime,data in images:
            part.add_related(data,maintype='image',subtype=mime.split('/')[1],cid='<'+cid+'>',disposition='inline')
    m.add_attachment(canonical(e),maintype='application',subtype='vnd.socialmail.event+json',filename='event.json')
    # A relayed reaction must NOT look like a reaction made by the relay author.
    if k=='react' and p['reaction']=='like':
        m.add_attachment('👍',subtype='plain',charset='utf-8',disposition='reaction')
    return m

def parse(raw):
    if len(raw)>rich.MAIL_LIMIT: raise ValueError('Письмо слишком велико')
    m=BytesParser(policy=policy.default).parsebytes(raw)
    if m.get('Socialmail-Version')!='1': return None
    parts=[p for p in m.walk() if p.get_content_type()==MIME]
    if len(parts)!=1: raise ValueError('Нет уникального события')
    def no_duplicates(pairs):
        d={}
        for k,v in pairs:
            if k in d: raise ValueError('Дублированный ключ')
            d[k]=v
        return d
    e=verify(json.loads(parts[0].get_payload(decode=True),object_pairs_hook=no_duplicates));
    if address(parseaddr(m['From'])[1])!=e['author']: raise ValueError('From не совпадает')
    return e
