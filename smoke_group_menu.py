# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from client import App
import friend_groups as fg

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        root.geometry('1120x820+0+0')
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.d['following']['a@example.org']='active'
        fg.set_members(app.d,'Работа',['a@example.org'])
        root.update()
        for theme in ('light','dark'):
            app.appearance_mode=theme;app.apply_theme();root.update()
            for active in ('','Друзья','Работа'):
                app.active_group=active;app.show('feed');root.update()
                style=ttk.Style(root)
                assert style.lookup('TNotebook.Tab','padding',('selected',))==style.lookup('TNotebook.Tab','padding',('!selected',))
                assert style.lookup('TNotebook.Tab','expand',('selected',))==style.lookup('TNotebook.Tab','expand',('!selected',))
                book=app.group_notebook
                assert book.index('current')==['','Друзья','Работа'].index(active)
                if active:
                    btn=next(w for w in book.master.winfo_children() if isinstance(w,tk.Button) and w.cget('text')=='⋯')
                    with patch.object(app,'group_menu') as mock:
                        btn.invoke();assert mock.call_args.args[1]==active
                def find_tab(index):
                    for y in range(min(50,book.winfo_height())):
                        for x in range(0,book.winfo_width(),3):
                            try:
                                if book.index('@%d,%d'%(x,y))==index:return x,y
                            except tk.TclError:pass
                    raise AssertionError('tab not visible')
                x,y=find_tab(2)
                with patch.object(app,'group_menu') as mock:
                    book.event_generate('<Button-3>',x=x,y=y);root.update()
                    assert mock.call_args.args[1]=='Работа'
        with patch('client.simpledialog.askstring',return_value='Коллеги'):
            app.rename_group('Работа')
        assert fg.members(app.d,'Коллеги')=={'a@example.org'}
        assert app.active_group=='Коллеги'
        with patch('client.messagebox.askyesno',return_value=True):
            app.delete_group('Коллеги')
        assert app.active_group=='' and 'Коллеги' not in fg.groups(app.d)
        assert app.d['following']['a@example.org']=='active'
        root.update()
        print('Group menus, rename/delete, equal tab padding, both themes: OK')
    finally:root.destroy()
