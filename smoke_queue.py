# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
import threading,time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from client import App
import friend_groups as fg

def until(root,condition):
    end=time.monotonic()+8
    while not condition():
        root.update()
        if time.monotonic()>end:raise AssertionError('timeout')
        time.sleep(.015)

class FakeMail:
    def __init__(self):
        self.gate=threading.Event();self.started=threading.Event();self.sent=[]
    def fetch_socialmail(self):
        self.started.set()
        if not self.gate.wait(6):raise TimeoutError('mock')
        return []
    def send(self,e,rs,known):
        self.sent.append((e,rs));return rs,[]

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.d['email']='me@example.org';app.d['followers']['reader@example.org']='active'
        m=FakeMail();app.transport=m;app.show('feed')
        app.sync()
        until(root,m.started.is_set)
        assert app.busy and app.ready() and app.require()
        assert not app.account_idle()
        with patch('client.messagebox.showinfo') as popup:
            app.compose()
            root.update()
            wins=[w for w in root.winfo_children() if isinstance(w,tk.Toplevel)]
            assert wins and not popup.called
            wins[-1].destroy()
        fg.add(app.d,'Коллеги');fg.set_members(app.d,'Коллеги',['reader@example.org']);app.store.save()
        results=[]
        e=app.store.make('post',{'text':'queued','media':[]})
        assert app.deliver(e,['reader@example.org'],lambda ok:results.append(('send',ok)))
        assert not app.deliver(e,['reader@example.org'],lambda ok:results.append(('duplicate',ok)))
        assert app.work('low',lambda:None,lambda _:results.append(('background',None)),background=True,key='low')
        app.work('high',lambda:None,lambda _:results.append(('foreground',None)))
        assert not m.sent
        m.gate.set()
        until(root,lambda:not app.busy and not app.waiting and len(results)==3)
        assert [x[0] for x in results]==['send','foreground','background'],results
        assert len(m.sent)==1
        m.gate.clear();m.started.clear();app.sync();until(root,m.started.is_set)
        e=app.store.make('post',{'text':'not sent','media':[]})
        failed=[]
        with patch('client.messagebox.showerror'):
            assert app.deliver(e,['reader@example.org'],lambda ok:results.append(('bad',ok)),fail=lambda:failed.append(True))
            app.d['followers'].pop('reader@example.org')
            m.gate.set()
            until(root,lambda:bool(failed) and not app.busy and not app.waiting)
        assert len(m.sent)==1 and app.ready() and not app.pending_keys
        print('Background sync, editable composer, foreground priority, duplicate guard, audience revocation: OK')
    finally:root.destroy()
