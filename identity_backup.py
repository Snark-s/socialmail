# SPDX-License-Identifier: MPL-2.0
"""Portable encrypted identity. Never includes mail credentials."""
import json, os, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from protocol import b64,unb,public,address,verify

MAGIC=b'Socialmail identity v1\x00'
MAX=100*1024*1024
IDENTITY_FIELDS=('secret','email','pins','following','followers','friend_groups','address_aliases','address_moves','migration_outbox','appearance','email_readers')
ARCHIVE_FIELDS=('events','sent','seen','audiences','post_scopes','history_grants','email_reply_seen','email_comments_pending','mail_comment_readers')

def derive(code,salt):
    return Scrypt(salt=salt,length=32,n=2**17,r=8,p=1).derive(code.encode('utf-8'))

def export_file(d,path,code,archive=False):
    if not code:raise ValueError('Введи пароль резервной копии.')
    if not d.get('email'):raise ValueError('Сначала подключи почту.')
    fields=IDENTITY_FIELDS+ARCHIVE_FIELDS if archive else IDENTITY_FIELDS
    raw=json.dumps({'format':1,'archive':bool(archive),'data':{k:d[k] for k in fields if k in d}},ensure_ascii=False).encode()
    if len(raw)>MAX-100:raise ValueError('Резервная копия слишком велика (лимит 100 МБ).')
    salt=os.urandom(16);nonce=os.urandom(12)
    encrypted=MAGIC+salt+nonce+AESGCM(derive(code,salt)).encrypt(nonce,raw,MAGIC)
    path=Path(path)
    fd,tmp=tempfile.mkstemp(prefix='.socialmail-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(encrypted)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def import_file(path,code):
    with open(path,'rb') as f:blob=f.read(MAX+1)
    if len(blob)>MAX or not blob.startswith(MAGIC) or len(blob)<len(MAGIC)+44:
        raise ValueError('Это не поддерживаемая резервная копия Socialmail.')
    i=len(MAGIC);salt=blob[i:i+16];nonce=blob[i+16:i+28]
    try:raw=AESGCM(derive(code,salt)).decrypt(nonce,blob[i+28:],MAGIC)
    except InvalidTag:raise ValueError('Неверный пароль или файл повреждён.') from None
    o=json.loads(raw)
    if o.get('format')!=1 or not isinstance(o.get('data'),dict):raise ValueError('Неизвестный формат резервной копии.')
    d=o['data'];public(d['secret'])
    if address(d['email'])!=d['email']:raise ValueError('Неверный адрес профиля.')
    result={'events':{},'sent':[],'seen':[],'audiences':{},'pins':{},'following':{},'followers':{}}
    result.update({k:v for k,v in d.items() if k in IDENTITY_FIELDS+ARCHIVE_FIELDS})
    for k in ('pins','following','followers','events','audiences','friend_groups','address_aliases','address_moves'):
        if k in result and not isinstance(result[k],dict):raise ValueError('Повреждённые данные профиля.')
    for e in result['events'].values():verify(e)
    result['remember_mail']=False;result['auto_share']=False
    return result

def fingerprint(d):
    import hashlib
    return hashlib.sha256(unb(public(d['secret']))).hexdigest()
