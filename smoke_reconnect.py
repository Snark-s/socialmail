# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from client import App
import mail_setup as ms

with TemporaryDirectory() as t:
    root=tk.Tk()
    try:
        app=App(root,Path(t)/'state.json',autoconnect=False)
        app.d['email']='test@example.org'
        app.d['remember_mail']=True
        app.cfg=ms.preset('test@example.org','Яндекс')
        with patch('client.ms.get_saved',return_value='synthetic-test'),patch.object(app,'connect') as conn,patch.object(app,'settings') as settings:
            assert app.restore_connection()
            conn.assert_called_once_with(app.cfg,'synthetic-test',True,quiet=True)
            assert app.reconnect_attempts==1
            app.connect_or_settings()
            assert conn.call_count==2 and not settings.called
            app.reconnect_attempts=1
            app.timer()
            assert conn.call_count==3
            app.reconnect_attempts=3
            app.timer()
            assert conn.call_count==3
            app.cfg={**app.cfg,'email':'other@example.org'}
            assert not app.restore_connection()
            assert conn.call_count==3
        app.cfg=ms.preset(app.d['email'],'Яндекс')
        with patch('client.ms.get_saved',return_value='synthetic-test'),patch.object(app,'connect') as conn:
            app.settings()
            root.update()
            def find(w):
                if isinstance(w,tk.Button) and w.cget('text')=='Подключить':return w
                return next((x for c in w.winfo_children() if (x:=find(c)) is not None),None)
            find(app.setup).invoke()
            assert conn.call_count==1
            assert conn.call_args.args[:3]==(app.cfg,'synthetic-test',True)
        print('Saved login, limited retry, exact config, empty password form: OK')
    finally:root.destroy()
