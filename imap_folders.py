# SPDX-License-Identifier: MPL-2.0
"""Selective IMAP sorting. No STORE, COPY fallback, DELETE or EXPUNGE."""
import re
from dataclasses import dataclass
from rich_content import MAIL_LIMIT

FOLDER='Socialmail'
LIMIT=200

@dataclass(frozen=True)
class Item:
    folder:str
    uid:bytes
    validity:bytes|None
    raw:bytes

def validity(s):
    _,data=s.response('UIDVALIDITY')
    if data and isinstance(data[0],bytes) and re.fullmatch(rb'[1-9][0-9]*',data[0]):
        return data[0]
    return None

def selected_rows(s,folder,include_replies=False):
    version=validity(s)
    typ,data=s.uid('search',None,'HEADER','Socialmail-Version','1')
    if typ!='OK':raise RuntimeError('IMAP: поиск Socialmail не удался.')
    ids=(data[0] or b'').split()[-LIMIT:]
    if include_replies:
        typ,reply=s.uid('search',None,'HEADER','Subject','SM-REPLY')
        if typ=='OK' and reply:ids+= (reply[0] or b'').split()[-LIMIT:]
    for uid in dict.fromkeys(ids):
        if not re.fullmatch(rb'[1-9][0-9]*',uid):continue
        typ,size=s.uid('fetch',uid,'(RFC822.SIZE)')
        if typ!='OK' or not size or size[0] is None:continue
        header=size[0] if isinstance(size[0],bytes) else size[0][0]
        hit=re.search(rb'RFC822.SIZE (\d+)',header)
        if not hit or int(hit[1])>MAIL_LIMIT:continue
        typ,parts=s.uid('fetch',uid,'(BODY.PEEK[])')
        if typ=='OK':
            for part in parts:
                if isinstance(part,tuple) and isinstance(part[1],bytes) and len(part[1])<=MAIL_LIMIT:
                    yield Item(folder,uid,version,part[1])

def read(s,include_replies=False):
    rows=[]
    if s.select(FOLDER,readonly=True)[0]=='OK':
        rows.extend(selected_rows(s,FOLDER,include_replies))
    if s.select('INBOX',readonly=True)[0]!='OK':raise RuntimeError('Не удалось открыть входящие.')
    rows.extend(selected_rows(s,'INBOX',include_replies))
    return rows

def candidates(store,rows):
    """Only exact events already accepted and saved by the application."""
    from protocol import parse
    result=[]
    for item in rows:
        if item.folder!='INBOX' or item.validity is None:continue
        try:
            e=parse(item.raw)
            if e and store.d['events'].get(e['id'])==e:result.append(item)
        except Exception:pass
    return result

def sort(s,rows):
    # No inbox mutation until the destination exists and is selectable.
    if s.select(FOLDER,readonly=True)[0]!='OK':
        if s.create(FOLDER)[0]!='OK' and s.select(FOLDER,readonly=True)[0]!='OK':
            return 0,'Не удалось создать папку Socialmail. Входящие не изменены.'
        if s.select(FOLDER,readonly=True)[0]!='OK':
            return 0,'Папка Socialmail недоступна. Входящие не изменены.'
    if not rows:return 0,'Папка Socialmail готова.'
    typ,data=s.capability()
    if typ!='OK' or b'MOVE' not in b' '.join(x for x in data if isinstance(x,bytes)).upper().split():
        return 0,'Почтовый сервер не поддерживает IMAP MOVE. Письма оставлены во входящих.'
    if s.select('INBOX',readonly=False)[0]!='OK':
        return 0,'Входящие недоступны для перемещения.'
    version=validity(s)
    if not version or any(x.folder!='INBOX' or x.validity!=version or not re.fullmatch(rb'[1-9][0-9]*',x.uid) for x in rows):
        return 0,'Почтовая папка изменилась. Перемещение отменено до следующего обновления.'
    uids=list(dict.fromkeys(x.uid for x in rows))
    moved=0
    for i in range(0,len(uids),20):
        batch=uids[i:i+20]
        typ,_=s.uid('MOVE',b','.join(batch),FOLDER)
        if typ!='OK':return moved,'Сервер не подтвердил перемещение части писем. Проверь папку Socialmail.'
        moved+=len(batch)
    return moved,''
