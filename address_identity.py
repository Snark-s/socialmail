# SPDX-License-Identifier: MPL-2.0
"""Authenticated one-way address transitions, preserving signed events."""
from protocol import address, public, event, verify

def current(d,a):
    aliases=d.get('address_aliases',{})
    seen=set()
    while a in aliases:
        if a in seen:raise ValueError('Цикл почтовых адресов.')
        seen.add(a);a=aliases[a]
    return a

def own(d,e):
    if not d.get('email'):return False
    return current(d,e['author'])==d['email'] and e['key']==public(d['secret'])

def same(d,a,b):
    return current(d,a)==current(d,b)

def replace_contact(d,old,new):
    for k in ('following','followers'):
        table=d.get(k,{})
        if old in table:table[new]=table.pop(old)
    for k,values in d.get('friend_groups',{}).items():
        d['friend_groups'][k]=list(dict.fromkeys(new if a==old else a for a in values))
    for k,values in d.get('audiences',{}).items():
        d['audiences'][k]=list(dict.fromkeys(new if a==old else a for a in values))
    for values in d.get('history_grants',{}).values():
        if old in values:values[new]=values.pop(old)
    d['sent']=[v.rsplit('|',1)[0]+'|'+new if v.endswith('|'+old) else v for v in d.get('sent',[])]
    for item in d.get('migration_outbox',[]):
        item['remaining']=list(dict.fromkeys(new if a==old else a for a in item['remaining']))

def known_addresses(d):
    return set(d.get('pins',{}))|set(d.get('following',{}))|set(d.get('followers',{}))|set(d.get('address_aliases',{}))|set(d.get('address_aliases',{}).values())|{d.get('email')}

def prepare(d,new):
    old=d['email'];new=address(new)
    if not old or new in known_addresses(d):raise ValueError('Новый адрес уже использовался в этом профиле.')
    if any(item['remaining'] for item in d.get('migration_outbox',[])):raise ValueError('Сначала заверши предыдущую рассылку смены адреса.')
    return event(d['secret'],new,'address_move',{'previous':old})

def local_move(d,e):
    verify(e)
    old=d['email'];new=e['author']
    if e['kind']!='address_move' or e['payload']['previous']!=old or e['key']!=public(d['secret']) or new in known_addresses(d):raise ValueError('Некорректная смена адреса.')
    recipients=sorted(a for a in (set(d.get('following',{}))|set(d.get('followers',{}))) if (d.get('following',{}).get(a)=='active' or d.get('followers',{}).get(a)=='active') and a not in d.get('email_readers',{}))
    d.setdefault('address_aliases',{})[old]=new
    # Plain-mail reply tokens belong to the old mailbox. Require fresh invitations.
    for a in list(d.get('email_readers',{})):
        d['followers'].pop(a,None)
    d['email_readers']={}
    d['email_comments_pending']={}
    d['email']=new
    d.setdefault('address_moves',{})[old]=e
    d.setdefault('migration_outbox',[]).append({'event':e,'remaining':recipients})

def accept_move(d,e):
    verify(e)
    old=e['payload']['previous'];new=e['author']
    if old==d.get('email') or current(d,old)!=old or new in known_addresses(d):return False
    if d.get('pins',{}).get(old)!=e['key']:return False
    if d.get('following',{}).get(old)!='active' and d.get('followers',{}).get(old)!='active':return False
    d['pins'][new]=e['key'] # Keep the old pin for historical signed events.
    d.setdefault('address_aliases',{})[old]=new
    d.setdefault('address_moves',{})[old]=e
    replace_contact(d,old,new)
    return True
