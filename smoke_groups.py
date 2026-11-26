# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from client import App
import friend_groups as g

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        root.withdraw()
        app=App(root,Path(t)/'state.json',autoconnect=False)
        root.update()
        assert [app.group_notebook.tab(i,'text') for i in range(3)]==['Все','Друзья','Работа']
        app.d['following']['a@example.org']='active'
        app.d['following']['b@example.org']='active'
        g.set_members(app.d,'Работа',['a@example.org'])
        app.show('feed');root.update()
        app.group_notebook.select(2);root.update()
        assert app.active_group=='Работа'
        app.show('friends');root.update()
        assert app.group_notebook.index('current')==2
        app.edit_group('Работа');root.update()
        for mode in ('dark','light'):
            app.appearance_mode=mode;app.apply_theme();root.update()
        dialog=[w for w in root.winfo_children() if isinstance(w,tk.Toplevel)][0]
        def find(w):
            if isinstance(w,tk.Listbox):return w
            return next((x for c in w.winfo_children() if (x:=find(c)) is not None),None)
        box=find(dialog);assert box.curselection()==(0,)
        box.selection_set(1)
        def press(w):
            if isinstance(w,tk.Button) and w.cget('text')=='Сохранить':w.invoke();return True
            return any(press(c) for c in w.winfo_children())
        assert press(dialog)
        root.update()
        assert g.members(app.d,'Работа')=={'a@example.org','b@example.org'}
        assert app.store.path.exists()
        print('Tabs, member dialog, theme switching and saving: OK')
    finally:root.destroy()
