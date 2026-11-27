# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from core import Store
from client import App
import social_features as social
import rich_content as rich

def walk(w):
    yield w
    for c in w.winfo_children():yield from walk(c)
def btn(w,name):
    return next(x for x in walk(w) if isinstance(x,tk.Button) and x.cget('text')==name)
def wait(root,fn):
    end=time.monotonic()+5
    while not fn():
        root.update()
        if time.monotonic()>end:raise AssertionError('timeout')
        time.sleep(.02)

class Mail:
    def __init__(self):self.sent=[]
    def send(self,e,rs,known):self.sent.append((e,rs));return rs,[]

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.d['email']='me@example.org';app.transport=Mail()
        peer=Store(Path(t)/'peer.json');peer.d['email']='peer@example.org'
        a=peer.d['email'];app.d['following'][a]='pending'
        app.store.receive(peer.make('accept',{},app.d['email']))
        app.store.receive(peer.make('profile',{'name':'Друг','bio':'Описание','revision':1}))
        app.show('profile');root.update()
        btn(root,'Редактировать профиль').invoke();root.update()
        w=next(x for x in root.winfo_children() if isinstance(x,tk.Toplevel))
        from tkinter import ttk
        next(x for x in walk(w) if isinstance(x,ttk.Entry)).insert(0,'Моё имя')
        next(x for x in walk(w) if isinstance(x,tk.Text)).insert('1.0','О себе')
        btn(w,'Сохранить и поделиться').invoke()
        wait(root,lambda:not app.busy and not app.waiting)
        assert app.display_name(app.d['email'])=='Моё имя'
        assert app.transport.sent[-1][0]['kind']=='profile'
        app.open_profile(a);root.update()
        assert app.page=='person' and app.display_name(a)=='Друг'
        btn(root,'Написать сообщение').invoke();root.update()
        btn(root,'Написать').invoke();root.update()
        w=next(x for x in root.winfo_children() if isinstance(x,tk.Toplevel))
        next(x for x in walk(w) if isinstance(x,tk.Text)).insert('1.0','Привет!')
        btn(w,'Отправить').invoke()
        wait(root,lambda:not app.busy and not app.waiting)
        assert social.conversation(app.d,a)[0]['payload']['text']=='Привет!'
        assert app.transport.sent[-1][1]==[a]
        incoming=peer.make('direct_message',{'text':'Ответ'},app.d['email'])
        app.store.receive(incoming);app.show('messages');root.update()
        assert incoming['id'] in app.d['seen']
        app.open_conversation('');root.update()
        img=rich.encode_image(Image.new('RGB',(180,100),'teal'))
        p=rich.payload([img]);p['album']='Прогулка'
        e=app.store.make('post',p);app.store.record(e)
        app.open_albums();root.update()
        btn(root,'Прогулка · 1 фото').invoke();root.update()
        assert app.album_selected=='Прогулка'
        assert app.photos
        app.open_albums(a);root.update()
        assert not app.photos
        print('Profile editor, personal page, two-way chat, read markers, album browsing: OK')
    finally:root.destroy()
