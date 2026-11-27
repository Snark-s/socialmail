# SPDX-License-Identifier: MPL-2.0
"""Local views over signed events. No directory, server, or implicit disclosure."""
from address_identity import current,own
from datetime import datetime

def latest_profile(d,email):
    email=current(d,email)
    return max((e for e in d['events'].values() if e['kind']=='profile' and current(d,e['author'])==email and (own(d,e) if email==d['email'] else e['key']==d['pins'].get(email))),key=lambda e:(e['payload']['revision'],e['id']),default=None)

def name(d,email):
    e=latest_profile(d,email)
    return (e['payload']['name'] if e else '') or email

def can_message(d,email):
    return email!=d['email'] and email in d['pins'] and (d['following'].get(email)=='active' or d['followers'].get(email)=='active')

def conversation(d,email):
    email=current(d,email)
    me=d['email']
    return sorted((e for e in d['events'].values() if e['kind']=='direct_message' and ((own(d,e) and current(d,e['target'])==email) or (current(d,e['author'])==email and e['key']==d['pins'].get(email) and current(d,e['target'])==me))),key=lambda e:(datetime.fromisoformat(e['time']),e['id']))

def posts(d,email):
    from lifecycle import deleted
    email=current(d,email)
    if email!=d['email'] and d['following'].get(email)!='active':return []
    return sorted((e for e in d['events'].values() if e['kind']=='post' and current(d,e['author'])==email and (own(d,e) if email==d['email'] else e['key']==d['pins'].get(email)) and not deleted(d,e)),key=lambda e:(datetime.fromisoformat(e['time']),e['id']),reverse=True)

def albums(d,email):
    result={}
    for e in posts(d,email):
        if any(b['type']=='image' for b in e['payload'].get('blocks',[])):
            result.setdefault(e['payload'].get('album','Фото из публикаций'),[]).append(e)
    return result
