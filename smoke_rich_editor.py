# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
import client
from block_editor import Editor
import rich_content as rich

def walk(w):
    yield w
    for c in w.winfo_children():yield from walk(c)

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=client.App(root,Path(t)/'state.json',autoconnect=False)
        app.d['email']='test@example.org';app.transport=object();app.show('feed');root.update()
        editors=[]
        def factory(*args,**kwargs):
            e=Editor(*args,**kwargs);editors.append(e);return e
        with patch('client.Editor',side_effect=factory):app.compose()
        root.update();e=editors[0]
        e.items[0]['text'].insert('1.0','Первый абзац')
        e.add(rich.encode_image(Image.new('RGB',(400,280),'teal')))
        e.items[-1]['caption'].insert(0,'Подпись')
        e.add({'type':'heading','text':'После фото'})
        e.add({'type':'paragraph','text':'Последний абзац'})
        e.move(e.items[2],-1);e.move(e.items[1],1)
        assert [b['type'] for b in e.blocks()]==['paragraph','image','heading','paragraph']
        w=e.window
        combo=next(w for w in walk(w) if isinstance(w,ttk.Combobox))
        combo.current(1);combo.event_generate('<<ComboboxSelected>>');root.update()
        pub=next(x for x in walk(w) if isinstance(x,tk.Button) and x.cget('text')=='Опубликовать')
        pub.invoke();root.update()
        assert not w.winfo_exists()
        post=next(p for p in app.d['events'].values() if p['kind']=='post')
        assert [b['type'] for b in post['payload']['blocks']]==['paragraph','image','heading','paragraph']
        assert len(app.photos)==1
        for page in ('friends','profile','settings','feed'):
            app.show(page);root.update()
        for mode in ('dark','light'):
            app.appearance_mode=mode;app.apply_theme();root.update()
        print('New feed, block editing/reordering, private publication, inline photo, four pages and themes: OK')
    finally:root.destroy()
