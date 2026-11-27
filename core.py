# SPDX-License-Identifier: MPL-2.0
import json, os, ssl, smtplib, imaplib
from contextlib import contextmanager
from pathlib import Path
from protocol import *
from lifecycle import deleted
import address_identity as ident

class Store:
    def __init__(self,path):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True)
        self.d=json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {'secret':new_key(),'email':'','pins':{},'following':{},'followers':{},'events':{},'sent':[], 'seen':[]}
    def save(self):
        tmp=self.path.with_suffix('.tmp'); tmp.write_text(json.dumps(self.d,ensure_ascii=False,indent=2),encoding='utf-8'); os.chmod(tmp,0o600); tmp.replace(self.path)
    def make(self,kind,payload,target=None): return event(self.d['secret'],self.d['email'],kind,payload,target)
    def pin(self,e):
        old=self.d['pins'].get(e['author'])
        if old and old!=e['key']: raise ValueError('Ключ изменился: '+e['author'])
        self.d['pins'][e['author']]=e['key']
    def check(self,e):
        verify(e); old=self.d['pins'].get(e['author']);
        if old and old!=e['key']: raise ValueError('Ключ изменился: '+e['author'])
    def receive(self,e):
        self.check(e); d=self.d; a=ident.current(d,e['author']); k=e['kind']; me=d['email']; p=e['payload']
        if a==me or e['id'] in d['events']: return False
        if k=='address_move':
            if not ident.accept_move(d,e):return False
            d['events'][e['id']]=e;self.save();return True
        if ident.current(d,e.get('target',me))!=me:return False
        if e['author']!=a and k in {'follow','accept','unfollow','history_request'}:return False
        if k=='follow': pass # explicit approval, no automatic pin
        elif k=='accept':
            if d['following'].get(a)!='pending': return False
            self.pin(e); d['following'][a]='active'
        elif k=='unfollow':
            if d['pins'].get(a)!=e['key']: return False
            d['followers'].pop(a,None)
        elif k=='post':
            if d['following'].get(a)!='active' or d['pins'].get(a)!=e['key']: return False
        elif k=='mail_comment':
            post=d['events'].get(p['post'])
            if not post or post['kind']!='post' or deleted(d,post) or ident.current(d,post['author'])!=a or post['key']!=e['key'] or d['following'].get(a)!='active' or d['pins'].get(a)!=e['key']:return False
        elif k=='delete_post':
            if d['pins'].get(a)!=e['key']:return False
            old=d['events'].get(p['post'])
            if old and (old['kind']!='post' or ident.current(d,old['author'])!=a or old['key']!=e['key']):return False
        elif k=='history_request':
            if d['followers'].get(a)!='active' or d['pins'].get(a)!=e['key']:return False
        elif k in {'profile','direct_message'}:
            if e['author']!=a or d['pins'].get(a)!=e['key'] or (d['following'].get(a)!='active' and d['followers'].get(a)!='active'):return False
            if k=='direct_message' and e.get('target')!=me:return False
        elif k=='avatar':
            if e['author']!=a or d['following'].get(a)!='active' or d['pins'].get(a)!=e['key']:return False
        elif k=='friend_permission':
            if e['author']!=a or e.get('target')!=me or (d['following'].get(a)!='active' and d['followers'].get(a)!='active') or d['pins'].get(a)!=e['key']:return False
        elif k=='friend_list_request':
            if e['author']!=a or e.get('target')!=me or d['followers'].get(a)!='active' or d['pins'].get(a)!=e['key']:return False
        elif k=='friend_list':
            if e['author']!=a or e.get('target')!=me or d['following'].get(a)!='active' or d['pins'].get(a)!=e['key']:return False
        elif k=='delete_comment':
            post=d['events'].get(p['post']);old=d['events'].get(p['comment'])
            if not post or post['kind']!='post' or ident.current(d,post['author'])!=me or a not in d.get('audiences',{}).get(p['post'],[]) or d['pins'].get(a)!=e['key']:return False
            if old and (old['kind']!='comment' or ident.current(d,old['author'])!=a or old['key']!=e['key'] or old['payload']['post']!=p['post']):return False
        elif k in {'comment','react'}:
            post=d['events'].get(p['post']);
            if not post or post['kind']!='post' or deleted(d,post) or ident.current(d,post['author'])!=me or d['followers'].get(a)!='active' or a not in d.get('audiences',{}).get(p['post'],[]) or d['pins'].get(a)!=e['key']: return False
        elif k=='relay':
            inner=p['event']; self.check(inner); post=d['events'].get(inner['payload']['post'])
            if ident.current(d,inner['target'])!=a:return False
            if not post or ident.current(d,post['author'])!=a or post['kind']!='post' or d['following'].get(a)!='active' or d['pins'].get(a)!=e['key']: return False
            if inner['kind']=='delete_comment':
                old=d['events'].get(inner['payload']['comment'])
                if old and (old['kind']!='comment' or not ident.same(d,old['author'],inner['author']) or old['key']!=inner['key'] or old['payload']['post']!=inner['payload']['post']):return False
            else:self.pin(inner)
            d['events'].setdefault(inner['id'],inner)
        d['events'][e['id']]=e; self.save(); return True
    def record(self,e): self.d['events'][e['id']]=e; self.save()
    def requests(self):
        return [e for e in self.d['events'].values() if e['kind']=='follow' and ident.current(self.d,e.get('target'))==self.d['email'] and ident.current(self.d,e['author'])!=self.d['email'] and (self.d['followers'].get(ident.current(self.d,e['author']))!='active' or ident.current(self.d,e['author']) in self.d.get('email_readers',{})) and e['id'] not in self.d['seen']]

class Mail:
    def __init__(self,cfg,password): self.c=cfg; self.p=password
    @contextmanager
    def smtp_connection(self):
        ctx=ssl.create_default_context()
        port=int(self.c.get('smtp_port',465))
        if port==587:
            conn=smtplib.SMTP(self.c['smtp'],port,timeout=25)
        else:
            conn=smtplib.SMTP_SSL(self.c['smtp'],port,timeout=25,context=ctx)
        with conn as s:
            if port==587:
                s.ehlo(); s.starttls(context=ctx); s.ehlo()
            s.login(self.c.get('smtp_user',self.c['email']),self.p)
            yield s
    def test_connection(self):
        ctx=ssl.create_default_context()
        try:
            with imaplib.IMAP4_SSL(self.c['imap'],int(self.c.get('imap_port',993)),ssl_context=ctx,timeout=25) as s:
                s.login(self.c.get('imap_user',self.c['email']),self.p)
                if s.select('INBOX',readonly=True)[0]!='OK':raise RuntimeError('IMAP: вход выполнен, но входящие недоступны.')
        except imaplib.IMAP4.abort:
            raise RuntimeError('IMAP: сервер разорвал соединение. Проверь доступ почтовых программ и соединение.') from None
        except imaplib.IMAP4.error:
            raise RuntimeError('IMAP (входящая почта): сервер отклонил вход. Проверь пароль приложения, логин и разрешения IMAP.') from None
        try:
            with self.smtp_connection():pass
        except smtplib.SMTPAuthenticationError as ex:
            raise RuntimeError(f'SMTP (исходящая почта): IMAP работает, но отправка не авторизована. Код SMTP: {ex.smtp_code}. Проверь пароль приложения и разрешения.') from None
        except smtplib.SMTPException:
            raise RuntimeError('SMTP (исходящая почта): не удалось завершить проверку подключения. IMAP работает.') from None
    def send_invitation(self,to,entry):
        from email_readers import invitation
        with self.smtp_connection() as s:s.send_message(invitation(self.c['email'],to,entry))
    def send(self,e,recipients,known=None,email_entries=None):
        from email_readers import publication,comment_mail
        email_entries=email_entries or {}
        # Deliberate small-session limit, no implicit retries.
        recipients=list(dict.fromkeys(recipients))
        if len(recipients)>20: raise ValueError('Лимит прототипа: 20 адресатов')
        if not recipients: return [],[]
        ctx=ssl.create_default_context(); done=[]; errors=[]
        with self.smtp_connection() as s:
            for r in recipients:
                try:
                    if r in email_entries and e['kind']=='post':m=publication(e,r,email_entries[r])
                    elif r in email_entries and (e['kind']=='mail_comment' or (e['kind']=='relay' and e['payload']['event']['kind']=='comment')):m=comment_mail(e,r,email_entries[r])
                    else:m=mail(e,r,known)
                    s.send_message(m);done.append(r)
                except Exception as ex: errors.append((r,str(ex)))
        return done,errors
    def send_archive(self,events,reader,email_entry=None):
        from email_readers import publication
        if len(events)>10:raise ValueError('Максимум 10 публикаций за раз.')
        done=[];errors=[]
        with self.smtp_connection() as s:
            for e in events:
                try:s.send_message(publication(e,reader,email_entry) if email_entry else mail(e,reader));done.append(e['id'])
                except Exception as ex:errors.append((e['id'],str(ex)))
        return done,errors
    @contextmanager
    def imap_connection(self):
        ctx=ssl.create_default_context()
        with imaplib.IMAP4_SSL(self.c['imap'],int(self.c.get('imap_port',993)),ssl_context=ctx,timeout=25) as s:
            s.login(self.c.get('imap_user',self.c['email']),self.p)
            yield s
    def fetch_socialmail(self,include_replies=False):
        import imap_folders
        with self.imap_connection() as s:
            return imap_folders.read(s,include_replies)
    def fetch(self):
        for item in self.fetch_socialmail():yield item.raw
    def sort_socialmail(self,rows):
        import imap_folders
        with self.imap_connection() as s:
            return imap_folders.sort(s,rows)
