# SPDX-License-Identifier: MPL-2.0
"""Explicitly shared snapshots, not a public directory."""
from address_identity import current
from protocol import verify,public

def related(d,a):
    return d.get('following',{}).get(a)=='active' or d.get('followers',{}).get(a)=='active'

def latest(events):
    return max(events,key=lambda e:(e['time'],e['kind']=='friend_permission' and not e['payload']['allow'],e['id']),default=None)

def permission(d,contact):
    return latest(e for e in d['events'].values() if e['kind']=='friend_permission' and current(d,e['author'])==contact and e.get('target')==d['email'] and e['key']==d['pins'].get(contact))

def own_permission(d,contact):
    e=latest(e for e in d['events'].values() if e['kind']=='friend_permission' and e['author']==d['email'] and e.get('target')==contact and e['key']==public(d['secret']))
    return bool(e and e['payload']['allow'])

def available(d,reader):
    if d['followers'].get(reader)!='active':return []
    result=[]
    for a in sorted(set(d['following'])|set(d['followers'])):
        if a==reader or not related(d,a):continue
        e=permission(d,a)
        if e and e['payload']['allow'] and e['author']==a:result.append(e)
    return result

def requests(d):
    return [e for e in d['events'].values() if e['kind']=='friend_list_request' and e.get('target')==d['email'] and d['followers'].get(e['author'])=='active' and e['id'] not in d['seen']]

def snapshot(d,author):
    if d['following'].get(author)!='active':return None
    return latest(e for e in d['events'].values() if e['kind']=='friend_list' and e['author']==author and e.get('target')==d['email'] and e['key']==d['pins'].get(author))
