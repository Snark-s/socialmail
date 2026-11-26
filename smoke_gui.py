# SPDX-License-Identifier: MPL-2.0
"""Run only with a desktop available; uses temporary data, never connects."""
import tkinter as tk
import tempfile
from pathlib import Path
from client import App
from protocol import event,new_key
import mail_setup
with tempfile.TemporaryDirectory() as tmp:
    root=tk.Tk()
    try:
        root.withdraw()
        app=App(root,Path(tmp)/'state.json',autoconnect=False)
        root.update()
        app.settings();root.update();app.setup.destroy()
        app.d['email']='a@gmail.com'
        app.d['following']['b@example.net']='active'
        p=event(new_key(),'b@example.net','post',{'text':'Пример публикации','media':['https://example.org/photo.jpg']})
        app.d['events'][p['id']]=p
        for page in ['feed','friends','profile','settings']:
            app.show(page);root.update()
            assert app.content.winfo_children()
        app.settings();root.update();app.setup.destroy()
        app.show('feed');root.update()
        print('GUI pages and both setup forms: OK')
        print('Credential backend:',type(mail_setup.vault()).__name__)
    finally:
        root.destroy()
