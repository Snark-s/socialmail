# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from client import App
from core import Store
import friend_groups as fg
import lifecycle as life
import friend_directory as fd

def walk(w):
    yield w
    for c in w.winfo_children():yield from walk(c)
def find(w,text):
    return next(x for x in walk(w) if isinstance(x,tk.Button) and x.cget('text')==text)

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        root.geometry('1200x850')
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.d['email']='me@example.org';app.transport=object()
        name='Друзья';app.active_group=name
        app.show('feed');root.update()
        app.compose();root.update()
        w=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        tx=next(x for x in walk(w) if isinstance(x,tk.Text))
        tx.insert('1.0','Before friends joined')
        find(w,'Опубликовать').invoke();root.update()
        assert not w.winfo_exists()
        p=next(x for x in app.d['events'].values() if x['kind']=='post')
        assert app.d['post_scopes'][p['id']]=={'mode':'group','group':name}
        assert app.d['audiences'][p['id']]==[]
        assert p in fg.visible_posts(app.d,name)
        r=Store(Path(t)/'reader.json');r.d['email']='reader@example.org'
        q=r.make('follow',{},app.d['email']);app.store.receive(q);app.store.pin(q)
        app.d['followers'][r.d['email']]='active'
        fg.set_members(app.d,name,[r.d['email']]);app.store.save()
        assert life.archive(app.d,r.d['email'],name)==[p]
        app.share_group_history(name);root.update()
        w=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        find(w,'Выбрать публикации').invoke();root.update()
        w=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        box=next(x for x in walk(w) if isinstance(x,tk.Listbox))
        assert box.size()==1
        w.destroy()
        pic=Path(t)/'avatar.png';Image.new('RGB',(200,200),'teal').save(pic)
        with patch('client.filedialog.askopenfilename',return_value=str(pic)),patch('client.messagebox.askyesno',return_value=True),patch.object(app,'send_avatar') as send:
            app.choose_avatar()
            assert send.call_args.args[1]==[r.d['email']]
        root.update()
        assert app.avatar_event(app.d['email'])['payload']['image']
        assert any(hasattr(x,'photo') for x in walk(root))
        app.d['following'][r.d['email']]='active'
        app.show('friends');root.update()
        find(root,'Друзья').invoke();root.update()
        w=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
        find(w,'Запросить / обновить список');w.destroy()
        print('Empty group publication, history selection, avatar display, friend list view: OK')
    finally:root.destroy()
