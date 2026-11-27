# SPDX-License-Identifier: MPL-2.0
"""Opt-in ordinary-mail participation. Bearer reply tokens are not signatures."""
import hashlib,hmac,secrets,re,html
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses,formatdate,make_msgid
from protocol import address,verify
import rich_content as rich
from lifecycle import deleted
from address_identity import own

MARK='SM-REPLY'
PAT=re.compile(r'\[SM-REPLY:(invite|[0-9a-f-]{36}):([0-9a-f]{64})\]')
MAX_REPLY=256000

def readers(d):return d.setdefault('email_readers',{})
def active(d,a):return readers(d).get(a,{}).get('status')=='active' and d['followers'].get(a)=='active'
def invite(d,a):
    a=address(a)
    if a==d['email'] or a in d['pins'] or d['followers'].get(a)=='active':raise ValueError('Этот адрес уже связан с профилем.')
    entry={'secret':secrets.token_hex(32),'status':'pending'}
    readers(d)[a]=entry
    return entry
def revoke(d,a):
    readers(d).pop(a,None)
    pending=d.get('email_comments_pending',{})
    for key,item in list(pending.items()):
        if item['reader']==a:pending.pop(key)
def token(entry,scope):
    return hmac.new(bytes.fromhex(entry['secret']),scope.encode('ascii'),hashlib.sha256).hexdigest()
def subject(entry,scope,title):
    return title+' ['+MARK+':'+scope+':'+token(entry,scope)+']'
def base(from_,to,subject_):
    m=EmailMessage(policy=policy.SMTP)
    m['From']=address(from_);m['To']=address(to);m['Subject']=subject_
    m['Date']=formatdate(localtime=False);m['Message-ID']=make_msgid(domain=from_.split('@')[1])
    return m
def invitation(from_,to,entry):
    m=base(from_,to,subject(entry,'invite','Socialmail: приглашение'))
    m.set_content('Привет! Приглашаю тебя читать мои публикации в Socialmail. Устанавливать приложение необязательно.\n\n'
                  'Чтобы подтвердить подписку, ответь на это письмо одним словом: Подписаться (или Subscribe). Сохрани тему письма.\n'
                  'После подписки ты сможешь получать записи и отвечать на них. Комментарии сначала увидит автор; он может предложить их другим читателям без указания твоего email.\n'
                  'Чтобы отказаться от подписки, ответь словом Отписаться (или Unsubscribe). Если не хочешь подписываться, просто проигнорируй письмо.\n'
                  'Клиент и открытый протокол: https://github.com/Snark-s/socialmail\n')
    return m
def publication(e,to,entry):
    verify(e)
    if e['kind']!='post':raise ValueError('Ожидалась публикация.')
    p=e['payload'];scope=e['id'];title='Socialmail: '+(p['text'].splitlines()[0][:70] if p['text'].strip() else 'Новая запись')
    title=title.replace(MARK,'SM')
    m=base(e['author'],to,subject(entry,scope,title))
    helptext='Ответь на это письмо, сохранив тему, чтобы прокомментировать. Автор может передать твой комментарий читателям без указания email. Для отписки ответь одним словом: Отписаться (Unsubscribe).'
    m.set_content(p['text']+'\n'+'\n'.join(p['media'])+'\n\n'+helptext)
    if 'blocks' in p:
        rendered,images=rich.mail_html(p['blocks'],e['id'])
        rendered=rendered.replace('</body>','<hr><p>'+html.escape(helptext)+'</p></body>')
        m.add_alternative(rendered,subtype='html')
        part=m.get_payload()[-1]
        for cid,mime,data in images:part.add_related(data,maintype='image',subtype=mime.split('/')[1],cid='<'+cid+'>',disposition='inline')
    from urllib.parse import quote
    m['List-Unsubscribe']='<mailto:'+quote(e['author'],safe='@')+'?subject='+quote(subject(entry,scope,'Unsubscribe'))+'&body=Unsubscribe>'
    return m

def new_text(m):
    part=m.get_body(preferencelist=('plain',))
    if part is None or part.get_content_disposition()=='attachment':return ''
    text=part.get_content()
    if not isinstance(text,str):return ''
    out=[]
    for line in text.splitlines():
        if line.lstrip().startswith('>') or line.strip()=='--' or re.match(r'^On .+wrote:$',line,re.I) or re.match(r'^.*(?:писал[аи]?|написал[аи]?):\s*$',line,re.I):break
        out.append(line)
    return '\n'.join(out).strip()

def receive(store,raw):
    """Accept only replies carrying a token for the exact sender and scope.
    No incoming content is executed; comments require manual approval."""
    d=store.d
    if not readers(d) or len(raw)>MAX_REPLY:return False
    m=BytesParser(policy=policy.default).parsebytes(raw)
    if 'Socialmail-Version' in m or m.get('Auto-Submitted','no').lower()!='no' or m.get('List-Id') or m.get('Precedence','').lower() in {'bulk','list','junk'}:return False
    if len(m.get_all('From',[]))!=1 or len(m.get_all('Subject',[]))!=1:return False
    addresses=getaddresses(m.get_all('From',[]))
    if len(addresses)!=1:return False
    try:a=address(addresses[0][1])
    except ValueError:return False
    entry=readers(d).get(a)
    if not entry:return False
    matches=PAT.findall(str(m['Subject']))
    if len(matches)!=1:return False
    scope,cap=matches[0]
    if not hmac.compare_digest(cap,token(entry,scope)):return False
    text=new_text(m)
    if not text or len(text)>12000:return False
    command=text.splitlines()[0].strip().casefold()
    mid=str(m.get('Message-ID','')).strip()
    dedup=hashlib.sha256((a+'|'+cap+'|'+(mid or text)).encode()).hexdigest()
    seen=d.setdefault('email_reply_seen',[])
    if dedup in seen:return False
    if scope!='invite':
        post=d['events'].get(scope)
        if not active(d,a) or not post or post['kind']!='post' or not own(d,post) or a not in d.get('audiences',{}).get(scope,[]):return False
    if command in {'отписаться','unsubscribe'}:
        d['followers'].pop(a,None);revoke(d,a)
        import friend_groups as fg
        if a not in d['following']:fg.forget_contact(d,a)
    elif scope=='invite':
        if command not in {'подписаться','subscribe'} or entry['status']!='pending' or a in d['pins']:return False
        entry['status']='active';d['followers'][a]='active'
    else:
        if deleted(d,post) or command in {'подписаться','subscribe'}:return False
        pending=d.setdefault('email_comments_pending',{})
        if len(pending)>=100:return False
        pending[dedup]={'reader':a,'post':scope,'text':text,'generation':entry['secret']}
    seen.append(dedup);store.save();return True

def approve(store,ident):
    d=store.d;item=d.get('email_comments_pending',{}).get(ident)
    if not item:return None
    a=item['reader'];post=d['events'].get(item['post'])
    if not active(d,a) or readers(d)[a]['secret']!=item['generation'] or not post or not own(d,post) or deleted(d,post) or a not in d.get('audiences',{}).get(post['id'],[]):raise ValueError('Подписка или публикация изменилась.')
    e=store.make('mail_comment',{'post':post['id'],'text':item['text']})
    d.setdefault('mail_comment_readers',{})[e['id']]=a
    d['events'][e['id']]=e;d['email_comments_pending'].pop(ident);store.save();return e

def comment_mail(e,to,entry):
    verify(e)
    if e['kind']=='mail_comment':
        p=e['payload'];intro='Комментарий почтового читателя (без собственной цифровой подписи), переданный автором записи:'
    elif e['kind']=='relay' and e['payload']['event']['kind']=='comment':
        inner=e['payload']['event'];p=inner['payload'];intro='Комментарий '+inner['author']+', переданный автором записи:'
    else:raise ValueError('Ожидался комментарий.')
    m=base(e['author'],to,subject(entry,p['post'],'Socialmail: комментарий по почте'))
    m.set_content(intro+'\n\n'+p['text']+'\n\nОтветь на письмо, чтобы прокомментировать запись. Для отписки ответь: Отписаться.')
    return m
