# SPDX-License-Identifier: MPL-2.0
"""Signed removal requests and voluntary archive sharing."""
from address_identity import current
import friend_groups as fg

def deleted(d,e):
    if e['kind'] not in ('post','comment'):return False
    for x in d.get('events',{}).values():
        if current(d,x.get('author'))!=current(d,e.get('author')) or x.get('key')!=e.get('key'):continue
        p=x.get('payload',{})
        if e['kind']=='post' and x['kind']=='delete_post' and p.get('post')==e.get('id'):return True
        if e['kind']=='comment' and x['kind']=='delete_comment' and p.get('comment')==e.get('id') and p.get('post')==e.get('payload',{}).get('post') and current(d,x.get('target'))==current(d,e.get('target')):return True
    return False
def history_requests(d):
    return [e for e in d['events'].values() if e['kind']=='history_request' and current(d,e.get('target'))==d['email'] and d['followers'].get(current(d,e['author']))=='active' and e['id'] not in d['seen']]
def may_relay(d,e,reader):
    from datetime import datetime
    grant=d.get('history_grants',{}).get(e['payload']['post'],{}).get(reader)
    return grant is None or datetime.fromisoformat(e['time'])>=datetime.fromisoformat(grant)
def archive(d,reader,group=None):
    if d['followers'].get(reader)!='active':return []
    if group is not None and (group not in fg.groups(d) or reader not in fg.members(d,group)):return []
    def allowed(e):
        scope=d.get('post_scopes',{}).get(e['id'],{})
        if group is None:return scope.get('mode','all')=='all'
        return scope.get('mode')=='group' and scope.get('group')==group
    return sorted([e for e in d['events'].values() if e['kind']=='post' and e['author']==d['email'] and not deleted(d,e) and allowed(e) and reader not in d.get('audiences',{}).get(e['id'],[])],key=lambda e:(e['time'],e['id']),reverse=True)
