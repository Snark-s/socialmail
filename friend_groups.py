# SPDX-License-Identifier: MPL-2.0
"""Private, local lists. They can be used as explicit publication audiences."""
from address_identity import current
DEFAULTS=('Друзья','Работа')
ALL=''

def groups(d):
    return d.setdefault('friend_groups',{name:[] for name in DEFAULTS})

def name_for(d,raw,except_name=None):
    name=' '.join(raw.split())
    if not name or len(name)>40:
        raise ValueError('Название должно содержать от 1 до 40 символов.')
    if name.casefold()=='все' or name=='＋':
        raise ValueError('Это название зарезервировано.')
    if any(n.casefold()==name.casefold() and n!=except_name for n in groups(d)):
        raise ValueError('Такая группа уже существует.')
    return name

def add(d,raw):
    name=name_for(d,raw)
    groups(d)[name]=[]
    return name

def rename(d,old,raw):
    name=name_for(d,raw,old)
    if name!=old:
        d['friend_groups']={name if n==old else n:v for n,v in groups(d).items()}
        for scope in d.get('post_scopes',{}).values():
            if scope.get('mode')=='group' and scope.get('group')==old:scope['group']=name
    return name

def remove(d,name):
    groups(d).pop(name,None)
    for scope in d.get('post_scopes',{}).values():
        if scope.get('mode')=='group' and scope.get('group')==name:
            scope['group']=None;scope['removed_group']=name

def contacts(d):
    return set(d.get('following',{})) | set(d.get('followers',{}))

def members(d,name):
    if not name:return contacts(d)
    return set(groups(d).get(name,[])) & contacts(d)

def recipients(d,mode,name=None):
    active={a for a,s in d.get('followers',{}).items() if s=='active' and a!=d.get('email')}
    if mode=='all':return sorted(active)
    if mode=='private':return []
    if mode=='group' and name in groups(d):return sorted(active & members(d,name))
    raise ValueError('Выбери существующую аудиторию.')

def set_members(d,name,addresses):
    if name not in groups(d):raise ValueError('Группа не найдена.')
    groups(d)[name]=sorted(set(addresses)&contacts(d))

def set_contact(d,email,names):
    if email not in contacts(d):raise ValueError('Этот человек не входит в твои контакты.')
    names=set(names)
    for name in groups(d):
        current=set(members(d,name))
        current.discard(email)
        if name in names:current.add(email)
        set_members(d,name,current)

def forget_contact(d,email):
    for name in groups(d):
        groups(d)[name]=[a for a in groups(d)[name] if a!=email]

def visible_posts(d,name=ALL):
    authors=members(d,name)
    return [e for pid,e in d.get('events',{}).items()
            if e['kind']=='post' and
            ((current(d,e['author'])==d.get('email') and (not name or (d.get('post_scopes',{}).get(pid,{}).get('mode')=='group' and d.get('post_scopes',{}).get(pid,{}).get('group')==name))) or
             (current(d,e['author']) in authors and d.get('following',{}).get(current(d,e['author']))=='active'))]
