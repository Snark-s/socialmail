# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from tkinter import ttk
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from client import App,paste_shortcut

def descendants(w):
    yield w
    for c in w.winfo_children():yield from descendants(c)

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.settings()
        root.update()
        fields=[w for w in descendants(app.setup) if type(w)==ttk.Entry]
        email=fields[0];email.clipboard_get=lambda:'friend@example.org'
        email.event_generate('<<Paste>>');root.update()
        assert email.get()=='friend@example.org'
        email.selection_range(0,'end');email.clipboard_get=lambda:'new@example.org'
        assert paste_shortcut(SimpleNamespace(keycode=86,keysym='Cyrillic_em',widget=email))=='break'
        assert email.get()=='new@example.org'
        email.selection_range(0,'end');email.clipboard_get=lambda:'button@example.org'
        btn=next(w for w in descendants(app.setup) if isinstance(w,tk.Button) and w.cget('text')=='Вставить')
        btn.invoke();assert email.get()=='button@example.org'
        email.configure(state='readonly')
        email.event_generate('<<Paste>>');assert email.get()=='button@example.org'
        testwin=tk.Toplevel(root);testwin.geometry('500x400')
        for cls in (tk.Entry,ttk.Entry,tk.Text):
            w=cls(testwin);w.pack();root.update();w.clipboard_get=lambda:'one\r\ntwo'
            w.event_generate('<<Paste>>');root.update()
            got=w.get('1.0','end-1c') if cls==tk.Text else w.get()
            assert got==('one\ntwo' if cls==tk.Text else 'onetwo'),(cls,repr(got),w.winfo_ismapped())
            w.destroy()
        print('Email paste, Cyrillic shortcut handler, paste button, readonly safety, global input paste: OK')
    finally:root.destroy()
