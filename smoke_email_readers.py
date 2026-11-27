# SPDX-License-Identifier: MPL-2.0
import tkinter as tk,time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from email.message import EmailMessage
from client import App
import email_readers as er

def walk(w):
    yield w
    for c in w.winfo_children():yield from walk(c)
def button(w,name):
    return next(x for x in walk(w) if isinstance(x,tk.Button) and x.cget('text')==name)
def wait(root,fn):
    end=time.monotonic()+6
    while not fn():
        root.update()
        if time.monotonic()>end:raise AssertionError('timeout')
        time.sleep(.02)
class Mail:
    def __init__(self):self.sent=[];self.inv=None
    def send_invitation(self,a,entry):self.inv=er.invitation('me@example.org',a,entry)
    def send(self,e,rs,known,email_entries=None):self.sent.append((e,rs,email_entries));return rs,[]
def reply(msg,text,mid):
    m=EmailMessage();m['From']='reader@example.org';m['To']='me@example.org';m['Subject']='Re: '+str(msg['Subject']);m['Message-ID']='<'+mid+'@example.org>';m.set_content(text);return m.as_bytes()
with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=App(root,Path(t)/'state.json',autoconnect=False);app.d['email']='me@example.org';app.transport=Mail()
        app.show('friends');root.update()
        with patch('client.simpledialog.askstring',return_value='reader@example.org'),patch('client.messagebox.askyesno',return_value=True):
            button(root,'＋ Пригласить по обычной почте').invoke()
        wait(root,lambda:not app.busy and not app.waiting)
        assert app.transport.inv is not None
        assert er.receive(app.store,reply(app.transport.inv,'Subscribe','join'))
        app.show('friends');root.update()
        p=app.store.make('post',{'text':'Hello','media':[]})
        def done(ok):
            app.d.setdefault('audiences',{})[p['id']]=ok;app.store.record(p)
        assert app.deliver(p,['reader@example.org'],done)
        wait(root,lambda:not app.busy and not app.waiting)
        e,rs,entries=app.transport.sent[-1]
        assert rs==['reader@example.org'] and 'reader@example.org' in entries
        m=er.publication(e,rs[0],entries[rs[0]])
        assert er.receive(app.store,reply(m,'Great post','comment'))
        app.show('friends');root.update();button(root,'Добавить комментарий').invoke()
        app.show('feed');root.update()
        assert any(x['kind']=='mail_comment' for x in app.d['events'].values())
        assert er.receive(app.store,reply(m,'Unsubscribe','leave'))
        assert not er.active(app.d,'reader@example.org')
        print('Invitation UI, opt-in, delivery, comment approval and unsubscribe: OK')
    finally:root.destroy()
