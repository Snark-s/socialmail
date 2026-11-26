# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from tkinter import ttk
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
import client
from appearance import PALETTES, resolve
from core import Store

with TemporaryDirectory() as temp:
    path=Path(temp)/'state.json'
    root=tk.Tk()
    try:
        root.withdraw()
        app=client.App(root,path,autoconnect=False)
        app.show('settings')
        for mode in ('dark','light','system'):
            app.theme_var.set(mode);app.choose_theme();root.update()
            assert app.current_theme==resolve(mode)
            assert root.cget('bg')==PALETTES[resolve(mode)]['BG']
            assert Store(path).d['appearance']==mode
            for page in ('feed','friends','profile','settings'):
                app.show(page);root.update()
                assert app.content.cget('bg')==PALETTES[resolve(mode)]['BG']
        with patch('client.resolve',return_value='dark'):
            app.apply_theme()
            assert app.current_theme=='dark'
        app.settings();root.update()
        assert app.setup.cget('bg')==PALETTES['dark']['WHITE']
        entry=ttk.Entry(app.setup,show='*');entry.insert(0,'old')
        entry.selection_range(0,'end')
        entry.clipboard_get=lambda:'test password'
        assert client.paste_shortcut(SimpleNamespace(keycode=86,keysym='Cyrillic_em',widget=entry))=='break'
        assert entry.get()=='test password'
        entry.selection_range(0,'end')
        entry.clipboard_get=lambda:'new\r\nvalue'
        assert client.paste_shortcut(SimpleNamespace(keycode=86,keysym='v',widget=entry))=='break'
        assert entry.get()=='newvalue'
        with patch('client.resolve',return_value='light'):
            app.apply_theme()
            assert app.setup.cget('bg')==PALETTES['light']['WHITE']
            assert entry.get()=='newvalue'
        app.setup.destroy()
        print('Light/dark/system, persistence, live recoloring and both paste shortcuts: OK')
    finally:
        root.destroy()
