# SPDX-License-Identifier: MPL-2.0
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox, filedialog
from pathlib import Path
from datetime import datetime, timezone
import queue, threading, webbrowser, io, urllib.request, urllib.parse
from core import Store, Mail
from protocol import address, parse
import mail_setup as ms
import friend_groups as fg
import lifecycle as life
import friend_directory as directory
import avatar_codec
import social_features as social
import email_readers as legacy
import identity_backup as backup
import imap_folders
import rich_content as rich
from block_editor import Editor
import address_identity as ident

from appearance import PALETTES, MODES, resolve
globals().update(PALETTES['light'])
FONT=('Segoe UI',11)
ASSETS=Path(__file__).resolve().parent/'assets'

def set_app_identity():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Socialmail.Desktop')
    except (AttributeError,OSError):pass

def label(parent,text='',color=None,bg=None,size=11,bold=False,**kw):
    return tk.Label(parent,text=text,fg=color or INK,bg=bg or WHITE,font=('Segoe UI',size,'bold' if bold else 'normal'),anchor='w',justify='left',**kw)
def button(parent,text,fn,primary=False):
    return tk.Button(parent,text=text,command=fn,relief='flat',bd=0,padx=13,pady=8,
                     font=FONT,bg=BLUE if primary else BUTTON,fg=ON if primary else INK,
                     activebackground=BLUE if primary else HOVER,activeforeground=ON if primary else INK,cursor='hand2')
def paste_entry(widget):
    try:
        if str(widget.cget('state')) in ('disabled','readonly'):return 'break'
        if isinstance(widget,ttk.Entry) and widget.instate(('disabled',)):return 'break'
        if isinstance(widget,ttk.Entry) and widget.instate(('readonly',)):return 'break'
        text=widget.clipboard_get()
        if isinstance(widget,tk.Text):
            if widget.tag_ranges('sel'):widget.delete('sel.first','sel.last')
            widget.insert('insert',text.replace('\r\n','\n').replace('\r','\n'))
        else:
            text=text.replace('\r','').replace('\n','')
            if widget.selection_present():widget.delete('sel.first','sel.last')
            widget.insert('insert',text)
    except tk.TclError:pass
    return 'break'
def paste_shortcut(e):
    if e.keycode==86 or e.keysym.lower() in ('v','cyrillic_em'):
        return paste_entry(e.widget)
def bind_paste(widget):
    widget.bind('<Control-KeyPress>',paste_shortcut)
    widget.bind('<Control-v>',lambda e:paste_entry(e.widget))
    widget.bind('<Control-V>',lambda e:paste_entry(e.widget))
    widget.bind('<Shift-Insert>',lambda e:paste_entry(e.widget))
    widget.bind('<<Paste>>',lambda e:paste_entry(e.widget))
def install_paste(root):
    # Class bindings also cover fields in standard Tk dialogs created later.
    for cls in ('Entry','TEntry','TCombobox','Text','Spinbox','TSpinbox'):
        root.bind_class(cls,'<Control-KeyPress>',paste_shortcut)
        for seq in ('<Control-v>','<Control-V>','<Shift-Insert>','<<Paste>>'):
            root.bind_class(cls,seq,lambda e:paste_entry(e.widget))
def clear(parent):
    for w in parent.winfo_children(): w.destroy()
def when(e):
    try:return datetime.fromisoformat(e['time']).astimezone().strftime('%d.%m.%Y  %H:%M')
    except Exception:return e['time']

class App:
    def __init__(self,root,store_path=None,autoconnect=True):
        self.root=root; install_paste(root); root.title('Socialmail 0.6.1'); root.geometry('1240x850'); root.minsize(860,600)
        self.brand_icon=None
        try:
            root.iconbitmap(default=str(ASSETS/'socialmail.ico'))
            self.brand_icon=tk.PhotoImage(master=root,file=str(ASSETS/'icon_40.png'))
        except tk.TclError:pass
        self.store=Store(store_path or Path.home()/'.socialmail'/'state.json'); self.d=self.store.d
        fg.groups(self.d);self.active_group=''
        self.appearance_mode=self.d.get('appearance','system')
        if self.appearance_mode not in MODES:self.appearance_mode='system'
        self.current_theme=None;self.apply_theme()
        self.cfg=self.d.get('config',{}); self.transport=None; self.busy=False; self.jobs=queue.Queue()
        self.waiting=[];self.active_job=None;self.completing=False;self.exclusive=False;self.pending_keys=set();self.reconnect_attempts=0
        root.protocol('WM_DELETE_WINDOW',self.close_app)
        self.page='feed'; self.profile_person='';self.chat_person='';self.album_person='';self.album_selected=None; self.setup=None; self.photos=[]; self.status=tk.StringVar(value='Нет подключения')
        style=ttk.Style(root); style.theme_use('clam'); style.configure('TEntry',padding=7,font=FONT)
        head=tk.Frame(root,bg=WHITE,padx=22,pady=9);head.pack(fill='x')
        if self.brand_icon is not None:tk.Label(head,image=self.brand_icon,bg=WHITE,bd=0).pack(side='left',padx=(0,10))
        label(head,'Socialmail',ACCENT,size=22,bold=True).pack(side='left')
        self.connect_button=button(head,'Подключить почту',self.connect_or_settings,True);self.connect_button.pack(side='right')
        self.refresh_button=button(head,'↻ Обновить',lambda:self.sync(True));self.refresh_button.pack(side='right',padx=8)
        body=tk.Frame(root,bg=BG);body.pack(fill='both',expand=True)
        side=tk.Frame(body,bg=WHITE,width=200,padx=12,pady=16);side.pack(side='left',fill='y');side.pack_propagate(False)
        self.nav={}
        for key,name in [('feed','⌂   Лента'),('friends','♧   Друзья'),('messages','✉   Сообщения'),('albums','▧   Фотоальбомы'),('profile','◉   Мой профиль'),('settings','⚙   Настройки')]:
            self.nav[key]=button(side,name,lambda p=key:self.open_albums() if p=='albums' else self.open_conversation('') if p=='messages' else self.show(p));self.nav[key].configure(anchor='w',pady=11);self.nav[key].pack(fill='x',pady=3)
        button(side,'＋  Написать',self.compose,True).pack(fill='x',pady=(22,0))
        label(side,'Только твои подписки.\nБез рекомендаций.\nБез рекламы.',MUTED,wraplength=180).pack(side='bottom',fill='x')
        area=tk.Frame(body,bg=BG);area.pack(side='left',fill='both',expand=True)
        self.canvas=tk.Canvas(area,bg=BG,highlightthickness=0)
        scroll=ttk.Scrollbar(area,orient='vertical',command=self.canvas.yview);scroll.pack(side='right',fill='y')
        self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=scroll.set)
        self.content=tk.Frame(self.canvas,bg=BG,padx=20,pady=20)
        self.win=self.canvas.create_window((0,0),window=self.content,anchor='nw')
        self.content.bind('<Configure>',lambda _:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',self.layout_feed)
        self.root.bind_all('<MouseWheel>',self.wheel)
        foot=tk.Frame(root,bg=WHITE,padx=16,pady=8);foot.pack(fill='x',side='bottom')
        tk.Label(foot,textvariable=self.status,fg=MUTED,bg=WHITE,font=('Segoe UI',10),anchor='w').pack(fill='x')
        self.show('feed');self.root.after(100,self.poll_jobs);self.root.after(45000,self.timer);self.root.after(1500,self.theme_timer)
        if autoconnect:self.root.after(250,self.restore_connection)
    def apply_theme(self):
        new=resolve(self.appearance_mode)
        if new==self.current_theme:return
        old=PALETTES[self.current_theme or 'light'];palette=PALETTES[new]
        mapping={old[k]:palette[k] for k in old}
        globals().update(palette);self.current_theme=new
        style=ttk.Style(self.root);style.theme_use('clam')
        style.configure('.',background=WHITE,foreground=INK,fieldbackground=BG,bordercolor=LINE,
                        lightcolor=LINE,darkcolor=LINE,troughcolor=BG,selectbackground=BLUE,selectforeground=ON)
        style.configure('TEntry',padding=7,font=FONT,fieldbackground=BG,foreground=INK,insertcolor=INK)
        style.configure('TCombobox',fieldbackground=BG,foreground=INK,arrowcolor=INK)
        style.map('TCombobox',fieldbackground=[('readonly',BG)],foreground=[('readonly',INK)])
        style.map('TEntry',fieldbackground=[('readonly',WHITE),('disabled',WHITE)],foreground=[('disabled',MUTED)])
        style.configure('TRadiobutton',background=WHITE,foreground=INK,indicatorcolor=BG)
        style.map('TRadiobutton',background=[('active',BUTTON)],indicatorcolor=[('selected',BLUE)])
        style.configure('TNotebook',background=BG,borderwidth=0,tabmargins=(0,0,0,0))
        style.configure('TNotebook.Tab',background=BUTTON,foreground=INK,padding=(14,9),font=FONT,expand=(0,0,0,0))
        style.map('TNotebook.Tab',background=[('selected',BLUE),('active',HOVER)],foreground=[('selected',ON)],
                  padding=[('selected',(14,9)),('!selected',(14,9))],
                  expand=[('selected',(0,0,0,0)),('!selected',(0,0,0,0))])
        style.configure('Vertical.TScrollbar',background=BUTTON,arrowcolor=INK,troughcolor=BG)
        style.map('Vertical.TScrollbar',background=[('active',HOVER)])
        self.root.option_add('*TCombobox*Listbox.background',BG)
        self.root.option_add('*TCombobox*Listbox.foreground',INK)
        self.root.option_add('*TCombobox*Listbox.selectBackground',BLUE)
        self.root.option_add('*TCombobox*Listbox.selectForeground',ON)
        self.root.option_add('*Dialog.background',WHITE)
        self.root.option_add('*Dialog.foreground',INK)
        def recolor(w):
            for option in ('background','foreground','activebackground','activeforeground','highlightbackground','highlightcolor','selectcolor','insertbackground','selectbackground','selectforeground','disabledforeground'):
                try:
                    value=str(w.cget(option))
                    if value in mapping:w.configure(**{option:mapping[value]})
                except tk.TclError:pass
            if isinstance(w,tk.Text):
                w.configure(bg=BG,fg=INK,insertbackground=INK,selectbackground=BLUE,selectforeground=ON)
            elif isinstance(w,tk.Listbox):
                w.configure(bg=BG,fg=INK,selectbackground=BLUE,selectforeground=ON)
            elif isinstance(w,tk.Checkbutton):
                w.configure(activebackground=WHITE,activeforeground=INK,selectcolor=BG)
            for child in w.winfo_children():recolor(child)
        recolor(self.root);self.root.configure(bg=BG)
        # Recolour existing widgets in place: drafts, scroll position and focus survive.
        if hasattr(self,'nav'):
            for k,b in self.nav.items():
                b.configure(bg=BLUE if k==self.page else BUTTON,fg=ON if k==self.page else INK,
                            activebackground=BLUE if k==self.page else HOVER,activeforeground=ON if k==self.page else INK)
        if hasattr(self,'theme_var'):self.theme_var.set(self.appearance_mode)
    def choose_theme(self):
        mode=self.theme_var.get()
        if mode not in MODES:return
        self.appearance_mode=mode;self.d['appearance']=mode;self.store.save();self.apply_theme()
    def theme_timer(self):
        self.apply_theme()
        self.root.after(1500,self.theme_timer)
    def layout_feed(self,e):
        width=min(e.width,820)
        self.canvas.coords(self.win,max(0,(e.width-width)//2),0)
        self.canvas.itemconfigure(self.win,width=width)
    def wheel(self,e):
        if self.setup and self.setup.winfo_exists():return
        if isinstance(e.widget,(tk.Text,tk.Entry,ttk.Entry,tk.Listbox)):return
        if e.delta:self.canvas.yview_scroll(int(-e.delta/120),'units')
    def card(self):
        f=tk.Frame(self.content,bg=WHITE,padx=18,pady=15,highlightthickness=1,highlightbackground=LINE);f.pack(fill='x',pady=(0,12));return f
    def title(self,title,sub=None):
        label(self.content,title,bg=BG,size=23,bold=True).pack(fill='x',pady=(0,6))
        if sub:label(self.content,sub,MUTED,BG,wraplength=690).pack(fill='x',pady=(0,16))
    def show(self,page=None,keep=False):
        pos=self.canvas.yview()[0] if keep else 0
        if page:self.page=page
        clear(self.content);self.photos=[]
        for k,b in self.nav.items():b.configure(bg=BLUE if k==self.page else BUTTON,fg=ON if k==self.page else INK,activebackground=BLUE if k==self.page else HOVER,activeforeground=ON if k==self.page else INK)
        self.connect_button.configure(text='Почта подключена' if self.transport else 'Подключить почту')
        unread=sum(e['kind']=='direct_message' and not ident.own(self.d,e) and e['id'] not in self.d['seen'] for e in self.d['events'].values())
        self.nav['messages'].configure(text='✉   Сообщения'+(' · '+str(unread) if unread else ''))
        getattr(self,'render_'+self.page)()
        self.content.update_idletasks();self.canvas.configure(scrollregion=self.canvas.bbox('all'));self.canvas.yview_moveto(pos)
    def ready(self):
        if self.exclusive:
            self.status.set('Меняется подключение почты. Повтори действие после подключения.')
            return False
        return True
    def account_idle(self):
        if self.busy or self.waiting or self.completing or self.exclusive:
            self.status.set('Для смены подключения или профиля дождись завершения почтовых операций.')
            return False
        return True
    def close_app(self):
        if self.busy or self.waiting:
            if not messagebox.askyesno('Выход','Есть незавершённые операции. При выходе очередь не сохранится, а уже начатая отправка может завершиться частично. Выйти?',parent=self.root):return
        self.root.destroy()
    def require(self):
        if not self.ready():return False
        if not self.transport:self.connect_or_settings();return False
        return True
    def work(self,caption,task,done,failed=None,*,background=False,exclusive=False,key=None,prepare=None):
        if self.exclusive:return False
        if exclusive and not self.account_idle():return False
        if key is not None and key in self.pending_keys:
            self.status.set('Это действие уже в очереди.');return False
        if key is not None:self.pending_keys.add(key)
        if exclusive:self.exclusive=True
        job=(caption,task,done,failed,background,exclusive,key,prepare)
        if background:self.waiting.append(job)
        else:
            i=next((i for i,j in enumerate(self.waiting) if j[4]),len(self.waiting))
            self.waiting.insert(i,job)
        if self.busy or self.completing:
            self.status.set('В очереди: '+str(len(self.waiting))+' · '+caption)
        else:self.start_next()
        return True
    def start_next(self):
        if self.busy or self.completing or not self.waiting:return
        job=self.waiting.pop(0)
        caption,task,done,failed,background,exclusive,key,prepare=job
        self.busy=True;self.active_job=job
        self.status.set(caption+(' · В очереди: '+str(len(self.waiting)) if self.waiting else ''))
        try:
            if prepare:task=prepare()
        except Exception as ex:
            self.jobs.put((job,False,ex));return
        def runner():
            try:self.jobs.put((job,True,task()))
            except Exception as ex:self.jobs.put((job,False,ex))
        threading.Thread(target=runner,daemon=True).start()
    def poll_jobs(self):
        if self.completing:return
        try:
            while True:
                job,ok,result=self.jobs.get_nowait()
                caption,task,done,failed,background,exclusive,key,prepare=job
                self.busy=False;self.active_job=None;self.completing=True
                if exclusive:self.exclusive=False
                if key is not None:self.pending_keys.discard(key)
                try:
                    if ok:done(result)
                    elif failed:failed(result)
                    else:
                        self.status.set('Не удалось выполнить операцию: '+self.friendly(result))
                        if not background:messagebox.showerror('Socialmail',self.friendly(result),parent=self.root)
                except Exception as ex:
                    self.status.set('Не удалось сохранить изменения: '+self.friendly(ex))
                    if not background:messagebox.showerror('Socialmail',self.friendly(ex),parent=self.root)
                finally:self.completing=False
                self.start_next()
        except queue.Empty:pass
        self.root.after(100,self.poll_jobs)
    def friendly(self,ex):
        import imaplib,smtplib,ssl,socket
        if isinstance(ex,(imaplib.IMAP4.error,smtplib.SMTPAuthenticationError)):
            return 'Почта не приняла вход. Проверь адрес, пароль приложения и разрешение доступа почтовых программ.'
        if isinstance(ex,ssl.SSLError):return 'Не удалось установить защищённое соединение. Проверь сервер и настройки.'
        if isinstance(ex,(TimeoutError,socket.gaierror,ConnectionError)):return 'Не удалось связаться с почтой. Проверь интернет и настройки.'
        return str(ex)
    def restore_connection(self):
        if self.transport or not self.cfg or not self.d.get('remember_mail'):return False
        if self.cfg.get('email')!=self.d.get('email'):return False
        if self.exclusive:return True
        if not self.account_idle():return True
        try:code=ms.get_saved(self.d['email'])
        except Exception:code=None
        if not code:
            self.status.set('Сохранённый пароль недоступен. Подключи почту заново.')
            self.reconnect_attempts=3;return False
        self.reconnect_attempts+=1
        self.connect(self.cfg,code,True,quiet=True)
        return True
    def connect_or_settings(self):
        if self.transport:self.settings();return
        if self.exclusive:return
        self.reconnect_attempts=0
        if not self.restore_connection():self.settings()
    def settings(self,migrate=False):
        if not self.account_idle():return
        if self.setup and self.setup.winfo_exists():self.setup.lift();return
        w=tk.Toplevel(self.root);self.setup=w;w.title('Подключение почты');w.geometry('560x660');w.configure(bg=WHITE);w.transient(self.root)
        w.columnconfigure(0,weight=1)
        f=tk.Frame(w,bg=WHITE,padx=24,pady=20);f.pack(fill='both',expand=True)
        label(f,'Войти в Socialmail',size=21,bold=True).pack(fill='x')
        label(f,'Используй отдельный тестовый почтовый ящик. Новой регистрации нет.',MUTED,wraplength=500).pack(fill='x',pady=(6,14))
        email=tk.StringVar(value='' if migrate else self.d.get('email',''));provider=tk.StringVar(value=ms.provider_for(email.get()))
        code=tk.StringVar();save=tk.BooleanVar(value=True);manual=tk.BooleanVar(value=False)
        saved_available=False
        if not migrate and self.d.get('remember_mail') and self.cfg.get('email')==self.d.get('email'):
            try:saved_available=bool(ms.get_saved(self.d['email']))
            except Exception:pass
        def entry(text,var,secret=False):
            label(f,text,bold=True).pack(fill='x',pady=(7,2))
            e=ttk.Entry(f,textvariable=var,show='•' if secret else '');e.pack(fill='x');return e
        label(f,'Твой email',bold=True).pack(fill='x',pady=(7,2))
        email_row=tk.Frame(f,bg=WHITE);email_row.pack(fill='x')
        e=ttk.Entry(email_row,textvariable=email);bind_paste(e)
        if self.d['email'] and not migrate:e.configure(state='readonly')
        else:button(email_row,'Вставить',lambda:paste_entry(e)).pack(side='right',padx=(6,0))
        e.pack(side='left',fill='x',expand=True)
        label(f,'Почтовый сервис',bold=True).pack(fill='x',pady=(8,2))
        combo=ttk.Combobox(f,textvariable=provider,values=list(ms.PROVIDERS)+['Другая почта'],state='readonly');combo.pack(fill='x')
        password_entry=entry('Пароль приложения (не обычный пароль почты)',code,True)
        bind_paste(password_entry)
        if saved_available:label(f,'Пароль сохранён. Для прежних параметров оставь поле пустым.',MUTED,size=10,wraplength=500).pack(fill='x',pady=(3,0))
        button(f,'Вставить пароль',lambda:paste_entry(password_entry)).pack(anchor='e',pady=(4,0))
        hint=label(f,'',MUTED,wraplength=500);hint.pack(fill='x',pady=8)
        link=button(f,'Где получить пароль?',lambda:webbrowser.open(ms.PROVIDERS[provider.get()][4]) if provider.get() in ms.PROVIDERS else None)
        link.pack(anchor='w')
        tk.Checkbutton(f,text='Запомнить в защищённом хранилище Windows',variable=save,bg=WHITE,fg=INK,activebackground=WHITE,activeforeground=INK,selectcolor=BG,font=FONT).pack(anchor='w',pady=8)
        adv=tk.Frame(f,bg=WHITE);fields={k:tk.StringVar(value=str(self.cfg.get(k,v))) for k,v in [('imap',''),('smtp',''),('imap_port',993),('smtp_port',465),('login','')]}
        for k,txt in [('imap','Входящий сервер (IMAP)'),('smtp','Исходящий сервер (SMTP)'),('imap_port','Порт входящей почты'),('smtp_port','Порт исходящей почты (465 или 587)'),('login','Логин, если отличается от email')]:
            rr=tk.Frame(adv,bg=WHITE);rr.pack(fill='x',pady=2);label(rr,txt).pack(side='left');ttk.Entry(rr,textvariable=fields[k],width=23).pack(side='right')
        def update(*_):
            p=provider.get()
            if p in ms.PROVIDERS:
                hint.configure(text=ms.PROVIDERS[p][5]);link.configure(state='normal');adv.pack_forget();w.geometry('560x620' if saved_available else '560x590')
            else:
                hint.configure(text='Для собственного домена выбери известный почтовый сервис, если знаешь его. Иначе нужны параметры из инструкции провайдера.')
                link.configure(state='disabled');adv.pack(fill='x',before=submit,pady=4);w.geometry('590x760')
        def choose(*_):
            p=ms.provider_for(email.get())
            if p!='Другая почта':provider.set(p)
            else:provider.set('Другая почта')
            update()
        def go():
            if not self.account_idle():return
            try:
                a=address(email.get());p=provider.get()
                if migrate:ident.prepare(self.d,a)
                elif self.d['email'] and a!=self.d['email']:raise ValueError('Этот профиль уже привязан к другому адресу.')
                cfg=ms.preset(a,p) if p in ms.PROVIDERS else ms.custom(a,**{k:v.get() for k,v in fields.items()})
                if not code.get().strip() and saved_available and not migrate and cfg==self.cfg:
                    stored=ms.get_saved(a)
                    if stored:
                        self.connect(cfg,stored,save.get(),dialog=w);return
                secret=code.get().strip()
                if p=='Gmail':secret=secret.replace(' ','')
                if not secret:raise ValueError('Введи пароль приложения.')
                # Changing provider is explicit; never send credentials to guessed hosts.
                self.connect(cfg,secret,save.get(),dialog=w,migrate=migrate)
            except Exception as ex:messagebox.showerror('Подключение',str(ex),parent=w)
        submit=button(f,'Подключить',go,True);submit.pack(fill='x',pady=(12,0))
        email.trace_add('write',choose);combo.bind('<<ComboboxSelected>>',update)
        if not migrate and self.cfg.get('provider') in ms.PROVIDERS:provider.set(self.cfg['provider'])
        update();e.focus_set()
    def connect(self,cfg,code,save,dialog=None,quiet=False,migrate=False):
        mail=Mail(cfg,code)
        move=ident.prepare(self.d,cfg['email']) if migrate else None
        first=not self.d.get('email')
        def done(_):
            old=self.d.get('email')
            if move:
                ident.local_move(self.d,move)
                try:ms.forget(old)
                except Exception:pass
            self.cfg=cfg;self.d['email']=cfg['email'];self.d['config']=cfg;self.transport=mail;self.reconnect_attempts=0
            remembered=False
            try:
                if save:ms.remember(cfg['email'],code);remembered=True
                else:ms.forget(cfg['email'])
            except Exception:pass
            self.d['remember_mail']=remembered;self.store.save()
            if dialog and dialog.winfo_exists():dialog.destroy()
            self.status.set('Почта подключена.' if not save or remembered else 'Почта подключена. Пароль не удалось сохранить.')
            self.show(keep=True)
            if move:
                self.show('settings');self.notify_move()
            else:
                if first and messagebox.askyesno('Резервная копия Socialmail','Сохранить зашифрованную копию профиля? Это позволит вернуть профиль при потере компьютера.',parent=self.root):self.export_identity()
                self.sync()
        def fail(ex):
            self.status.set('Не удалось подключить почту: '+self.friendly(ex)+(' Повтор подключения автоматически.' if quiet and self.reconnect_attempts<3 else ''))
            if not quiet:messagebox.showerror('Подключение',self.friendly(ex),parent=dialog or self.root)
        self.work('Проверяю вход в почту (без отправки писем)…',mail.test_connection,done,fail,exclusive=True)
    def disconnect(self):
        if not self.account_idle():return
        try:ms.forget(self.d['email'])
        except Exception:pass
        self.d['remember_mail']=False;self.d['auto_share']=False;self.store.save();self.transport=None;self.status.set('Почта отключена. Лента сохранена.');self.show()
    def timer(self):
        if not self.busy and not self.waiting and not self.exclusive:
            if self.transport:self.sync()
            elif self.reconnect_attempts<3 and not (self.setup and self.setup.winfo_exists()):self.restore_connection()
        self.root.after(45000,self.timer)
    def sync(self,manual=False):
        if not self.transport:
            if manual:self.connect_or_settings()
            return
        if self.exclusive or 'sync' in self.pending_keys or 'sort' in self.pending_keys:
            if manual:self.status.set('Лента уже обновляется.')
            return
        mail=self.transport
        def done(rows):
            n=bad=0;accepted=[]
            for row in rows:
                try:
                    e=parse(row.raw)
                    if e and self.store.receive(e):
                        n+=1
                        if e['kind']=='accept':accepted.append(e['author'])
                    elif e is None and legacy.receive(self.store,row.raw):n+=1
                except Exception:bad+=1
            report=f'Лента обновлена. Новых событий: {n}.'+(f' Отклонено: {bad}.' if bad else '')
            if n:self.show(keep=True)
            for a in accepted:
                profile=social.latest_profile(self.d,self.d['email'])
                if profile and profile['author']==self.d['email']:self.send_profile(profile,[a])
            def finish(extra=''):
                self.status.set(report+(' '+extra if extra else ''))
                if self.d.get('auto_share'):self.share_next()
            if self.d.get('sort_socialmail',False):
                # Persist accepted events before changing the mailbox.
                self.store.save()
                selected=imap_folders.candidates(self.store,rows)
                def sorted_ok(result):
                    count,note=result
                    finish((f'В Socialmail перемещено: {count}. ' if count else '')+note)
                def sorted_fail(ex):
                    finish('Сортировка не подтверждена сервером. Проверь папку Socialmail; лента сохранена.')
                self.work('Сортирую письма Socialmail…',lambda:mail.sort_socialmail(selected),sorted_ok,sorted_fail,background=True,key='sort',prepare=lambda:(lambda:mail.sort_socialmail(selected)) if self.d.get('sort_socialmail',False) else (lambda:(0,'Сортировка выключена.')))
            else:finish()
        def fail(ex):
            self.status.set('Не удалось обновить ленту: '+self.friendly(ex))
            if manual:messagebox.showerror('Обновление',self.friendly(ex),parent=self.root)
        self.work('Обновляю ленту…',lambda:mail.fetch_socialmail(True) if legacy.readers(self.d) else mail.fetch_socialmail(),done,fail,background=True,key='sync')
    def deliver(self,e,rs,done,caption='Отправляю…',fail=None,guard=None):
        rs=list(dict.fromkeys(rs))
        if not rs:done([]);return True
        if not self.require():return
        if len(rs)>20:messagebox.showwarning('Socialmail','В тестовой версии максимум 20 адресатов за одну операцию.',parent=self.root);return
        mail=self.transport;known=dict(self.d['events'])
        def finished(result):
            ok,errors=result
            self.status.set(f'Почта приняла: {len(ok)}. Ошибок: {len(errors)}.')
            done(ok)
            if errors:
                if fail:fail()
                messagebox.showwarning('Не всё доставлено','Почтовый сервер не принял часть сообщений. Повтор автоматически не выполняется.',parent=self.root)
        def failed(ex):
            if fail:fail()
            self.status.set('Отправка не подтверждена.');messagebox.showerror('Отправка',self.friendly(ex),parent=self.root)
        k=e['kind'];p=e['payload']
        key=('send',k,e.get('target'),p.get('post'),p.get('comment')) if k in {'follow','accept','unfollow','history_request','react','delete_post','delete_comment','address_move','friend_permission','friend_list_request','friend_list'} else ('relay',p['event']['id']) if k=='relay' else ('send',e['id'],tuple(rs)) if k in {'avatar','profile'} else ('send',e['id'])
        def prepare():
            if self.transport is not mail:raise ValueError('Подключение изменилось. Отправка отменена.')
            if any(ident.current(self.d,a)!=a for a in rs):raise ValueError('Адрес получателя изменился. Проверь адрес и отправь заново.')
            if k in ('post','relay','mail_comment') and any(self.d['followers'].get(a)!='active' for a in rs):raise ValueError('Состав подписчиков изменился. Проверь аудиторию и отправь заново.')
            if guard:guard()
            entries={a:legacy.readers(self.d)[a].copy() for a in rs if legacy.active(self.d,a)}
            if k=='mail_comment':
                post=self.d['events'].get(p['post'])
                if not post or life.deleted(self.d,post) or any(a not in self.d.get('audiences',{}).get(p['post'],[]) or not life.may_relay(self.d,e,a) for a in rs):raise ValueError('Аудитория комментария изменилась.')
            return (lambda:mail.send(e,rs,known,entries)) if entries else (lambda:mail.send(e,rs,known))
        return self.work(caption,lambda:mail.send(e,rs,known),finished,failed,key=key,prepare=prepare)
    def group_tabs(self):
        names=['']+list(fg.groups(self.d))
        if self.active_group not in names:self.active_group=''
        bar=tk.Frame(self.content,bg=BG);bar.pack(fill='x',pady=(0,12))
        book=ttk.Notebook(bar,height=1);book.pack(side='left',fill='x',expand=True)
        for name in names:
            book.add(ttk.Frame(book),text=name or 'Все')
        book.select(names.index(self.active_group))
        def changed(_):
            if not book.winfo_exists():return
            name=names[book.index('current')]
            if name!=self.active_group:
                self.active_group=name
                self.show()
        book.bind('<<NotebookTabChanged>>',changed)
        button(bar,'＋ Группа',self.create_group).pack(side='right',padx=(8,0))
        def right_click(e):
            try:
                index=book.index('@%d,%d'%(e.x,e.y))
            except tk.TclError:return
            name=names[index]
            if name:self.group_menu(book,name,e.x_root,e.y_root)
        book.bind('<Button-3>',right_click)
        if self.active_group:
            menu_button=button(bar,'⋯',lambda:self.group_menu(menu_button,self.active_group,menu_button.winfo_rootx(),menu_button.winfo_rooty()+menu_button.winfo_height()))
            menu_button.pack(side='right',padx=(4,0))
        if len(names)>5 or sum(len(n) for n in names)>40:
            choice=ttk.Combobox(self.content,values=['Все']+names[1:],state='readonly',width=24)
            choice.current(names.index(self.active_group));choice.pack(anchor='w',pady=(0,12))
            def choose(_):
                name=names[choice.current()]
                if name!=self.active_group:self.active_group=name;self.show()
            choice.bind('<<ComboboxSelected>>',choose)
        self.group_notebook=book
    def group_menu(self,anchor,name,x,y):
        if not name or name not in fg.groups(self.d):return
        menu=tk.Menu(anchor,tearoff=False,bg=WHITE,fg=INK,activebackground=BLUE,activeforeground=ON,font=FONT)
        menu.add_command(label='Состав группы',command=lambda:self.edit_group(name))
        menu.add_command(label='Переименовать',command=lambda:self.rename_group(name))
        menu.add_command(label='Поделиться историей группы',command=lambda:self.share_group_history(name))
        menu.add_separator()
        menu.add_command(label='Удалить группу',command=lambda:self.delete_group(name))
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
    def create_group(self):
        if not self.ready():return
        raw=simpledialog.askstring('Новая группа','Название группы друзей',parent=self.root)
        if raw is None:return
        try:
            self.active_group=fg.add(self.d,raw);self.store.save();self.show()
            self.edit_group(self.active_group)
        except ValueError as ex:messagebox.showerror('Группа',str(ex),parent=self.root)
    def rename_group(self,name):
        if not self.ready():return
        raw=simpledialog.askstring('Переименовать группу','Новое название',initialvalue=name,parent=self.root)
        if raw is None:return
        try:
            new=fg.rename(self.d,name,raw)
            if self.active_group==name:self.active_group=new
            self.store.save();self.show()
        except ValueError as ex:messagebox.showerror('Группа',str(ex),parent=self.root)
    def delete_group(self,name):
        if not self.ready():return
        if not messagebox.askyesno('Удалить группу','Удалить вкладку «'+name+'»? Подписки и публикации сохранятся в общей ленте, но история удалённой группы больше не будет доступна для рассылки.',parent=self.root):return
        fg.remove(self.d,name)
        if self.active_group==name:self.active_group=''
        self.store.save();self.show()
    def group_selector(self,title,caption,options,selected,save):
        w=tk.Toplevel(self.root);w.title(title);w.geometry('520x460');w.minsize(440,330);w.configure(bg=WHITE);w.transient(self.root)
        w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=18,pady=14);f.pack(fill='both',expand=True)
        label(f,title,size=18,bold=True).pack(fill='x')
        label(f,caption,MUTED,wraplength=460).pack(fill='x',pady=(5,12))
        body=tk.Frame(f,bg=WHITE);body.pack(fill='both',expand=True)
        scroll=ttk.Scrollbar(body,orient='vertical');scroll.pack(side='right',fill='y')
        box=tk.Listbox(body,selectmode='multiple',exportselection=False,font=FONT,bg=BG,fg=INK,selectbackground=BLUE,selectforeground=ON,
                       highlightthickness=1,highlightbackground=LINE,bd=0,yscrollcommand=scroll.set)
        box.pack(side='left',fill='both',expand=True);scroll.configure(command=box.yview)
        for i,opt in enumerate(options):
            box.insert('end',opt)
            if opt in selected:box.selection_set(i)
        if not options:label(f,'Пока некого добавить.',MUTED).pack(fill='x',pady=6)
        controls=tk.Frame(f,bg=WHITE);controls.pack(fill='x',pady=(12,0))
        def done():
            if not self.ready():return
            try:
                save([options[i] for i in box.curselection()]);self.store.save();w.destroy();self.show()
            except ValueError as ex:messagebox.showerror('Группа',str(ex),parent=w)
        button(controls,'Сохранить',done,True).pack(side='right')
        button(controls,'Отмена',w.destroy).pack(side='right',padx=8)
    def edit_group(self,name):
        if not self.ready():return
        self.group_selector('Группа: '+name,'Отметь людей для этой вкладки и аудитории публикаций. Это не меняет подписки и само по себе не отправляет письма.',
                            sorted(fg.contacts(self.d)),fg.members(self.d,name),lambda addresses:fg.set_members(self.d,name,addresses))
    def edit_contact_groups(self,email):
        if not self.ready():return
        names=list(fg.groups(self.d))
        if not names:
            raw=simpledialog.askstring('Новая группа','Название группы друзей',parent=self.root)
            if raw is None:return
            try:
                name=fg.add(self.d,raw);fg.set_members(self.d,name,[email]);self.store.save();self.show()
            except ValueError as ex:messagebox.showerror('Группа',str(ex),parent=self.root)
            return
        self.group_selector('Группы друзей',email+' — можно выбрать несколько групп.',names,
                            {name for name in names if email in fg.members(self.d,name)},lambda selected:fg.set_contact(self.d,email,selected))
    def group_actions(self):
        if not self.active_group:return
        name=self.active_group
        c=self.card();label(c,name,size=15,bold=True).pack(side='left')
        button(c,'Удалить',lambda:self.delete_group(name)).pack(side='right')
        button(c,'Переименовать',lambda:self.rename_group(name)).pack(side='right',padx=6)
        button(c,'Состав группы',lambda:self.edit_group(name),True).pack(side='right')
    def render_feed(self):
        self.title('Лента')
        self.group_tabs()
        c=self.card()
        rr=tk.Frame(c,bg=WHITE);rr.pack(fill='x')
        self.avatar(rr,self.d.get('email') or 'Я',42).pack(side='left',padx=(0,12))
        button(rr,'Что у тебя нового?',self.compose).pack(side='left',fill='x',expand=True)
        if not self.transport:
            label(c,'Подключи почту, чтобы подписываться и публиковать.',MUTED,wraplength=650).pack(fill='x',pady=8);button(c,'Подключить почту',self.settings,True).pack(anchor='w')
        else:
            rr=tk.Frame(c,bg=WHITE);rr.pack(fill='x',pady=(12,0))
            button(rr,'▧  Фото',lambda:self.compose('image')).pack(side='left')
            button(rr,'H  Статья',self.compose).pack(side='left',padx=8)
            button(rr,'Написать',self.compose,True).pack(side='right')
        events=[e for e in fg.visible_posts(self.d,self.active_group) if not life.deleted(self.d,e)]
        events.sort(key=lambda e:(datetime.fromisoformat(e['time']).timestamp(),e['id']),reverse=True)
        if not events:
            c=self.card();label(c,'Здесь пока тихо',size=16,bold=True).pack(fill='x')
            if self.active_group:
                label(c,'В этой группе пока нет публикаций. Добавь нужных друзей.',MUTED,wraplength=620).pack(fill='x',pady=8)
                button(c,'Настроить состав группы',lambda:self.edit_group(self.active_group)).pack(anchor='w')
            else:
                label(c,'Добавь друга по его почтовому адресу. Лента будет состоять только из выбранных тобой людей.',MUTED,wraplength=620).pack(fill='x',pady=8);button(c,'Найти друга по email',lambda:self.show('friends')).pack(anchor='w')
        for p in events:self.post_card(p)
    def delete_post(self,p):
        if not self.ready() or not ident.own(self.d,p) or life.deleted(self.d,p):return
        rs=list(self.d.get('audiences',{}).get(p['id'],[]))
        if len(rs)>20:
            messagebox.showwarning('Удаление','Пока поддерживается удаление для не более 20 исходных получателей.',parent=self.root);return
        if rs and not self.require():return
        if not messagebox.askyesno('Удалить публикацию','Скрыть публикацию и попросить получателей удалить её из ленты? Копии писем и сохранённые файлы могут остаться.',parent=self.root):return
        e=self.store.make('delete_post',{'post':p['id']})
        def done(ok):
            if rs and not ok:return
            self.store.record(e);self.show(keep=True)
        self.deliver(e,rs,done,'Передаю запрос удаления…')
    def delete_comment(self,p,q):
        if not self.ready() or not ident.own(self.d,q) or life.deleted(self.d,q):return
        own=ident.own(self.d,p)
        if not own and not self.require():return
        if not messagebox.askyesno('Удалить комментарий','Скрыть комментарий? Другие клиенты получат запрос удаления через автора публикации.',parent=self.root):return
        e=self.store.make('delete_comment',{'post':p['id'],'comment':q['id']},ident.current(self.d,p['author']))
        def done(ok):
            if own or ok:self.store.record(e);self.show(keep=True)
        self.deliver(e,[] if own else [ident.current(self.d,p['author'])],done,'Передаю запрос удаления…')
    def request_history(self,a):
        if not self.require() or self.d['following'].get(a)!='active':return
        if not messagebox.askyesno('История','Попросить '+a+' поделиться старыми публикациями? Автор сам выберет, что отправить.',parent=self.root):return
        e=self.store.make('history_request',{},a)
        self.deliver(e,[a],lambda ok:self.store.record(e) if ok else None,'Запрашиваю историю…')
    def share_group_history(self,name):
        if not self.require():return
        readers=fg.recipients(self.d,'group',name)
        if not readers:messagebox.showinfo('История группы','Сначала добавь в группу подтверждённого подписчика.',parent=self.root);return
        w=tk.Toplevel(self.root);w.title('История группы: '+name);w.geometry('500x350');w.configure(bg=WHITE);w.transient(self.root);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=18,pady=14);f.pack(fill='both',expand=True)
        label(f,'Кому показать историю?',size=18,bold=True).pack(fill='x')
        label(f,'Только подписчикам этой группы. Затем выбери конкретные записи.',MUTED,wraplength=450).pack(fill='x',pady=8)
        box=tk.Listbox(f,exportselection=False,bg=BG,fg=INK,font=FONT);box.pack(fill='both',expand=True)
        for a in readers:box.insert('end',a)
        box.selection_set(0)
        def choose():
            if not box.curselection():return
            reader=readers[box.curselection()[0]];w.destroy();self.share_history(None,reader=reader,group=name)
        button(f,'Выбрать публикации',choose,True).pack(anchor='e',pady=8)
    def share_history(self,request,reader=None,group=None):
        if not self.require():return
        reader=ident.current(self.d,request['author'] if request else reader)
        posts=life.archive(self.d,reader,group)
        if not posts:
            messagebox.showinfo('История','Нет новых для этого читателя публикаций в локальном архиве.',parent=self.root);return
        w=tk.Toplevel(self.root);w.title('Поделиться историей');w.geometry('660x540');w.configure(bg=WHITE);w.transient(self.root);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=18,pady=14);f.pack(fill='both',expand=True)
        label(f,'История группы: '+group if group else 'Поделиться историей',size=18,bold=True).pack(fill='x')
        label(f,'Читатель: '+reader+'\nВыбери до 10 публикаций, которые разрешаешь ему прочитать. Старые комментарии и реакции не отправляются.',MUTED,wraplength=590).pack(fill='x',pady=8)
        box=tk.Listbox(f,selectmode='multiple',exportselection=False,font=FONT,bg=BG,fg=INK,selectbackground=BLUE,selectforeground=ON)
        box.pack(fill='both',expand=True)
        for p in posts:box.insert('end',when(p)+'  '+p['payload']['text'].replace('\n',' ')[:100])
        preview=tk.Text(f,height=5,wrap='word',bg=BG,fg=INK);preview.pack(fill='x',pady=6)
        def inspect(_):
            sel=box.curselection();preview.delete('1.0','end')
            if sel:
                p=posts[sel[-1]];preview.insert('end',p['payload']['text']+'\n'+'\n'.join(p['payload']['media']))
        box.bind('<<ListboxSelect>>',inspect)
        def send():
            if not self.ready():return
            chosen=[posts[i] for i in box.curselection()]
            if not 1<=len(chosen)<=10:
                messagebox.showwarning('История','Выбери от 1 до 10 публикаций.',parent=w);return
            allowed={p['id'] for p in life.archive(self.d,reader,group)}
            if any(p['id'] not in allowed for p in chosen):
                messagebox.showwarning('История','Архив или подписка изменились. Открой окно заново.',parent=w);return
            mail=self.transport
            def done(result):
                ok,errors=result
                for pid in ok:
                    audience=self.d.setdefault('audiences',{}).setdefault(pid,[])
                    if reader not in audience:audience.append(reader)
                    self.d.setdefault('history_grants',{}).setdefault(pid,{})[reader]=datetime.now(timezone.utc).isoformat()
                    # Do not disclose discussion events already stored before granting archive access.
                    self.d['sent'].extend(x['id']+'|'+reader for x in self.d['events'].values() if x['kind'] in {'comment','react','delete_comment','mail_comment'} and x['payload']['post']==pid)
                if request and ok and not errors:self.d['seen'].append(request['id'])
                self.store.save()
                if w.winfo_exists():w.destroy()
                self.status.set(f'История: принято почтой {len(ok)}, ошибок {len(errors)}.');self.show('friends')
                if errors:messagebox.showwarning('История','Часть публикаций не отправлена. Запрос сохранён.',parent=self.root)
            def check_history():
                if self.transport is not mail or any(p['id'] not in {x['id'] for x in life.archive(self.d,reader,group)} for p in chosen):raise ValueError('Архив или подписка изменились. Выбери публикации заново.')
                entry=legacy.readers(self.d)[reader].copy() if legacy.active(self.d,reader) else None
                return (lambda:mail.send_archive(chosen,reader,entry)) if entry else (lambda:mail.send_archive(chosen,reader))
            self.work('Отправляю выбранную историю…',lambda:mail.send_archive(chosen,reader),done,key=('history',reader,group),prepare=check_history)
        button(f,'Отправить выбранное',send,True).pack(anchor='e',pady=6)
    def dismiss_history(self,e):
        if not self.ready():return
        self.d['seen'].append(e['id']);self.store.save();self.show('friends')
    def display_name(self,email):
        return social.name(self.d,email) if email else 'Мой профиль'
    def send_profile(self,e,readers):
        if not self.transport:return
        readers=sorted(set(a for a in readers if social.can_message(self.d,a)))
        for start in range(0,len(readers),20):
            batch=readers[start:start+20]
            def guard(batch=batch):
                if social.latest_profile(self.d,self.d['email'])!=e or any(not social.can_message(self.d,a) for a in batch):raise ValueError('Профиль или список контактов изменился.')
            self.deliver(e,batch,lambda ok:None,'Передаю данные профиля…',guard=guard)
    def edit_profile(self):
        if not self.ready() or not self.d.get('email'):return
        old=social.latest_profile(self.d,self.d['email'])
        w=tk.Toplevel(self.root);w.title('Редактировать профиль');w.geometry('580x430');w.configure(bg=WHITE);w.transient(self.root);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=20,pady=18);f.pack(fill='both',expand=True)
        label(f,'Имя и информация о себе',size=19,bold=True).pack(fill='x')
        label(f,'Эти данные будут отправлены подтверждённым контактам. Имя может быть псевдонимом.',MUTED,wraplength=530).pack(fill='x',pady=8)
        label(f,'Отображаемое имя',bold=True).pack(fill='x')
        name=ttk.Entry(f);name.pack(fill='x',pady=4)
        if old:name.insert(0,old['payload']['name'])
        label(f,'О себе',bold=True).pack(fill='x',pady=(10,4))
        bio=tk.Text(f,height=7,wrap='word',font=FONT,bg=BG,fg=INK,insertbackground=INK);bio.pack(fill='both',expand=True)
        if old:bio.insert('1.0',old['payload']['bio'])
        def save():
            try:
                previous=social.latest_profile(self.d,self.d['email'])
                rev=max(int(datetime.now(timezone.utc).timestamp()*1000000),1+(previous['payload']['revision'] if previous else 0))
                e=self.store.make('profile',{'name':name.get().strip(),'bio':bio.get('1.0','end-1c').strip(),'revision':rev})
                self.store.record(e);w.destroy();self.show('profile')
                self.send_profile(e,fg.contacts(self.d))
            except Exception as ex:messagebox.showerror('Профиль',str(ex),parent=w)
        button(f,'Сохранить и поделиться',save,True).pack(anchor='e',pady=10)
    def resend_profile(self):
        if not self.require():return
        e=social.latest_profile(self.d,self.d['email'])
        if not e:return
        if e['author']!=self.d['email']:
            e=self.store.make('profile',{**e['payload'],'revision':e['payload']['revision']+1});self.store.record(e)
        self.send_profile(e,fg.contacts(self.d))
    def open_profile(self,email):
        email=ident.current(self.d,email)
        if email==self.d['email']:self.show('profile');return
        self.profile_person=email;self.show('person')
    def render_person(self):
        a=self.profile_person;self.title(self.display_name(a))
        c=self.card();top=tk.Frame(c,bg=WHITE);top.pack(fill='x')
        self.avatar(top,a,100).pack(side='left',padx=(0,16))
        info=tk.Frame(top,bg=WHITE);info.pack(side='left',fill='x',expand=True)
        label(info,self.display_name(a),size=20,bold=True).pack(fill='x')
        label(info,a,MUTED,wraplength=600).pack(fill='x')
        e=social.latest_profile(self.d,a)
        if e and e['payload']['bio']:label(c,e['payload']['bio'],wraplength=680).pack(fill='x',pady=12)
        actions=tk.Frame(c,bg=WHITE);actions.pack(fill='x',pady=(12,0))
        if social.can_message(self.d,a):button(actions,'Написать сообщение',lambda:self.open_conversation(a),True).pack(side='left',padx=(0,4))
        if self.d['following'].get(a)=='active':
            button(actions,'Друзья',lambda:self.view_directory(a)).pack(side='left',padx=4)
            button(actions,'Запросить историю',lambda:self.request_history(a)).pack(side='left',padx=4)
        button(actions,'Фотоальбомы',lambda:self.open_albums(a)).pack(side='left',padx=4)
        label(c,'Здесь только записи, которые ты уже получил. Общедоступной страницы в интернете нет.',MUTED,wraplength=680,size=10).pack(fill='x',pady=8)
        for p in social.posts(self.d,a):self.post_card(p)
    def open_conversation(self,email):
        self.chat_person=ident.current(self.d,email) if email else '';self.show('messages')
    def render_messages(self):
        self.title('Сообщения','Личная переписка через почту. Не сквозное шифрование.')
        a=self.chat_person
        c=self.card()
        if a:
            button(c,'‹ Все диалоги',lambda:self.open_conversation('')).pack(anchor='w')
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=8)
            self.avatar(row,a,48).pack(side='left',padx=(0,10))
            button(row,self.display_name(a),lambda:self.open_profile(a)).pack(side='left')
            if social.can_message(self.d,a):button(row,'Написать',lambda:self.compose_message(a),True).pack(side='right')
            else:label(c,'Новые сообщения доступны только подтверждённым контактам.',MUTED,wraplength=650).pack(fill='x')
            events=social.conversation(self.d,a)
            unread=[e['id'] for e in events if not ident.own(self.d,e) and e['id'] not in self.d['seen']]
            if unread:
                self.d['seen'].extend(unread);self.store.save()
                count=sum(e['kind']=='direct_message' and not ident.own(self.d,e) and e['id'] not in self.d['seen'] for e in self.d['events'].values())
                self.nav['messages'].configure(text='✉   Сообщения'+(' · '+str(count) if count else ''))
            for e in events:
                own=ident.own(self.d,e)
                r=tk.Frame(self.content,bg=BG);r.pack(fill='x',pady=4)
                b=tk.Frame(r,bg=COMMENT if own else WHITE,padx=14,pady=9);b.pack(side='right' if own else 'left',fill='x')
                label(b,('Я' if own else self.display_name(a))+' · '+when(e),MUTED,bg=COMMENT if own else WHITE,size=10,bold=True).pack(fill='x')
                label(b,e['payload']['text'],bg=COMMENT if own else WHITE,wraplength=540).pack(fill='x',pady=(4,0))
            if not events:label(c,'Пока нет сообщений.',MUTED).pack(fill='x',pady=5)
            return
        people={a for a in fg.contacts(self.d) if social.can_message(self.d,a)}
        for e in self.d['events'].values():
            if e['kind']=='direct_message':
                a=ident.current(self.d,e['target'] if ident.own(self.d,e) else e['author'])
                if a!=self.d['email']:people.add(a)
        if not people:label(c,'После подтверждения подписки здесь появятся контакты для переписки.',MUTED,wraplength=650).pack(fill='x')
        chats=[(a,social.conversation(self.d,a)) for a in people]
        chats.sort(key=lambda x:(x[1][-1]['time'] if x[1] else '',x[0]),reverse=True)
        for a,events in chats:
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=6)
            self.avatar(row,a,42).pack(side='left',padx=(0,10))
            info=tk.Frame(row,bg=WHITE);info.pack(side='left',fill='x',expand=True)
            unread=sum(not ident.own(self.d,e) and e['id'] not in self.d['seen'] for e in events)
            button(info,self.display_name(a)+(' · '+str(unread)+' новых' if unread else ''),lambda a=a:self.open_conversation(a)).pack(anchor='w')
            if events:label(info,events[-1]['payload']['text'][:110],MUTED,size=10,wraplength=580).pack(fill='x')
    def compose_message(self,a):
        if not self.require() or not social.can_message(self.d,a):return
        w=tk.Toplevel(self.root);w.title('Сообщение · '+self.display_name(a));w.geometry('600x340');w.transient(self.root);w.configure(bg=WHITE);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=18,pady=16);f.pack(fill='both',expand=True)
        label(f,'Кому: '+self.display_name(a),size=16,bold=True).pack(fill='x')
        label(f,a+' · только этому адресату',MUTED).pack(fill='x',pady=5)
        body=tk.Text(f,wrap='word',font=FONT,bg=BG,fg=INK,insertbackground=INK);body.pack(fill='both',expand=True,pady=5);body.focus_set()
        def send():
            if not self.require() or not social.can_message(self.d,a):return
            try:e=self.store.make('direct_message',{'text':body.get('1.0','end-1c').strip()},a)
            except ValueError as ex:messagebox.showwarning('Сообщение',str(ex),parent=w);return
            def guard():
                if not social.can_message(self.d,a):raise ValueError('Связь с контактом изменилась.')
            def unlock():
                if w.winfo_exists():submit.configure(state='normal')
            def done(ok):
                if ok:
                    self.store.record(e)
                    if w.winfo_exists():w.destroy()
                    self.open_conversation(a)
                else:unlock()
            submit.configure(state='disabled')
            if not self.deliver(e,[a],done,'Отправляю сообщение…',unlock,guard):unlock()
        submit=button(f,'Отправить',send,True);submit.pack(anchor='e',pady=6)
    def open_albums(self,email=None,album=None):
        self.album_person=ident.current(self.d,email or self.d['email']);self.album_selected=album;self.show('albums')
    def new_album(self,name=None):
        if not self.require():return
        if name is None:name=simpledialog.askstring('Фотоальбом','Название альбома',parent=self.root)
        if name is None:return
        name=name.strip()
        if not 1<=len(name)<=100:messagebox.showwarning('Фотоальбом','Название: от 1 до 100 символов.',parent=self.root);return
        self.compose('image',album=name)
    def photo_view(self,b):
        from PIL import Image,ImageTk
        w=tk.Toplevel(self.root);w.title(b.get('caption') or 'Фотография');w.configure(bg=WHITE);w.transient(self.root)
        im=Image.open(io.BytesIO(rich.image_bytes(b)));im.thumbnail((max(240,min(1000,w.winfo_screenwidth()-100)),max(240,min(850,w.winfo_screenheight()-180))))
        photo=ImageTk.PhotoImage(im,master=w);pic=tk.Label(w,image=photo,bg=WHITE);pic.photo=photo;pic.pack(padx=12,pady=12)
        if b.get('caption'):label(w,b['caption'],wraplength=780).pack(fill='x',padx=12,pady=8)
    def render_albums(self):
        from PIL import Image,ImageTk
        a=self.album_person or self.d['email'];selected=self.album_selected;own=a==self.d['email']
        self.title('Фотоальбомы' if own else 'Фотоальбомы · '+self.display_name(a))
        c=self.card();albums=social.albums(self.d,a)
        if selected is not None:
            button(c,'‹ Все альбомы',lambda:self.open_albums(a)).pack(anchor='w')
            label(c,selected,size=18,bold=True).pack(fill='x',pady=8)
            if own:button(c,'＋ Добавить фотографии',lambda:self.new_album(selected),True).pack(anchor='w')
        elif own:button(c,'＋ Создать фотоальбом',self.new_album,True).pack(anchor='w')
        if not albums:label(c,'Пока нет фотографий.',MUTED).pack(fill='x',pady=8)
        groups=[(selected,albums.get(selected,[]))] if selected is not None else list(albums.items())
        def thumbnail(parent,b,size=(210,150)):
            with Image.open(io.BytesIO(rich.image_bytes(b))) as im:
                im.thumbnail(size);ph=ImageTk.PhotoImage(im.copy(),master=parent)
            self.photos.append(ph);return ph
        for name,posts in groups:
            photos=[b for p in posts for b in p['payload']['blocks'] if b['type']=='image']
            if not photos:continue
            if selected is None:
                card=self.card();ph=thumbnail(card,photos[0],(240,150))
                btn=tk.Button(card,image=ph,bg=WHITE,bd=0,command=lambda n=name:self.open_albums(a,n),cursor='hand2');btn.pack(side='left',padx=(0,14))
                button(card,name+' · '+str(len(photos))+' фото',lambda n=name:self.open_albums(a,n)).pack(side='left')
            else:
                card=self.card();grid=tk.Frame(card,bg=WHITE);grid.pack(fill='x')
                for i,b in enumerate(photos):
                    cell=tk.Frame(grid,bg=WHITE,padx=4,pady=6);cell.grid(row=i//3,column=i%3,sticky='n')
                    ph=thumbnail(cell,b,(190,140));tk.Button(cell,image=ph,bg=WHITE,bd=0,command=lambda b=b:self.photo_view(b),cursor='hand2').pack()
                    if b['caption']:label(cell,b['caption'],MUTED,size=10,wraplength=190).pack(fill='x')
    def avatar_event(self,email):
        email=ident.current(self.d,email)
        own=email==self.d.get('email')
        candidates=[e for e in self.d['events'].values() if e['kind']=='avatar' and ident.current(self.d,e['author'])==email and (ident.own(self.d,e) if own else e['key']==self.d['pins'].get(email))]
        return max(candidates,key=lambda e:(e['payload']['revision'],e['id']),default=None)
    def send_avatar(self,e,readers):
        if not self.transport:return
        readers=sorted(set(a for a in readers if not legacy.active(self.d,a)))
        for start in range(0,len(readers),20):
            batch=readers[start:start+20]
            def guard(batch=batch):
                if self.avatar_event(self.d['email'])!=e or any(self.d['followers'].get(a)!='active' for a in batch):raise ValueError('Аватар или подписка изменились.')
            self.deliver(e,batch,lambda ok:None,'Передаю аватар…',guard=guard)
    def choose_avatar(self,remove=False):
        if not self.ready() or not self.d.get('email'):return
        try:
            if remove:img=''
            else:
                path=filedialog.askopenfilename(parent=self.root,title='Выбрать аватар',filetypes=[('Изображения','*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff'),('Все файлы','*.*')])
                if not path:return
                img=avatar_codec.encode(path)
            readers=fg.recipients(self.d,'all')
            if not messagebox.askyesno('Аватар',('Убрать аватар?' if remove else 'Установить аватар?')+' Подтверждённые читатели смогут получить его копию по почте.',parent=self.root):return
            previous=self.avatar_event(self.d['email'])
            rev=max(int(datetime.now(timezone.utc).timestamp()*1000000),1+(previous['payload']['revision'] if previous else 0))
            e=self.store.make('avatar',{'image':img,'revision':rev});self.store.record(e)
            self.show('profile')
            if readers and not self.transport:self.status.set('Аватар сохранён. После подключения нажми «Обновить аватар у друзей».')
            elif readers:self.send_avatar(e,readers)
        except Exception as ex:messagebox.showerror('Аватар',str(ex),parent=self.root)
    def resend_avatar(self):
        if not self.require():return
        e=self.avatar_event(self.d['email'])
        if not e:return
        if e['author']!=self.d['email']:
            e=self.store.make('avatar',{'image':e['payload']['image'],'revision':e['payload']['revision']+1});self.store.record(e)
        self.send_avatar(e,fg.recipients(self.d,'all'))
    def avatar(self,parent,email,size=44):
        initial=(email.split('@')[0][:2] or 'Я').upper()
        a=tk.Canvas(parent,width=size,height=size,bg=WHITE,highlightthickness=0)
        e=self.avatar_event(email)
        if e and e['payload']['image']:
            try:
                from PIL import Image,ImageDraw,ImageTk
                im=avatar_codec.decode(e['payload']['image']).resize((size,size),Image.Resampling.LANCZOS).convert('RGBA')
                mask=Image.new('L',(size,size));ImageDraw.Draw(mask).ellipse((0,0,size-1,size-1),fill=255);im.putalpha(mask)
                a.photo=ImageTk.PhotoImage(im,master=a);a.create_image(size/2,size/2,image=a.photo);return a
            except Exception:pass
        a.create_oval(1,1,size-1,size-1,fill=BLUE,outline='')
        a.create_text(size/2,size/2,text=initial,fill=ON,font=('Segoe UI',12,'bold'))
        return a
    def post_card(self,p):
        c=self.card();own=ident.own(self.d,p)
        top=tk.Frame(c,bg=WHITE);top.pack(fill='x')
        self.avatar(top,p['author']).pack(side='left',padx=(0,12))
        meta=tk.Frame(top,bg=WHITE);meta.pack(side='left',fill='x',expand=True)
        author=button(meta,('Я · ' if own else '')+self.display_name(p['author']),lambda:self.open_profile(p['author']));author.configure(anchor='w',padx=0,pady=2,bg=WHITE);author.pack(fill='x')
        label(meta,when(p),MUTED,size=10).pack(fill='x',pady=(2,0))
        if p['payload'].get('album'):button(meta,'Фотоальбом: '+p['payload']['album'],lambda:self.open_albums(p['author'],p['payload']['album'])).pack(anchor='w')
        if own:
            button(top,'Удалить',lambda:self.delete_post(p)).pack(side='right')
            scope=self.d.get('post_scopes',{}).get(p['id'],{})
            caption={'all':'Все подписчики','private':'Только я','group':'Группа: '+str(scope.get('group') or '')}.get(scope.get('mode'),'')
            if caption:label(top,caption,MUTED,size=10).pack(side='right',padx=8)
        content=tk.Frame(c,bg=WHITE);content.pack(fill='x',pady=(12,2))
        if 'blocks' in p['payload']:self.render_blocks(content,p['payload']['blocks'])
        else:label(content,p['payload']['text'],wraplength=680,size=12).pack(fill='x',pady=(0,6))
        for url in p['payload']['media']:
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=3)
            label(row,url,MUTED,wraplength=420).pack(side='left',fill='x',expand=True)
            button(row,'Открыть',lambda u=url:webbrowser.open(u)).pack(side='right')
            button(row,'Показать фото',lambda u=url,container=c:self.preview(u,container)).pack(side='right',padx=4)
        ev=[e for e in self.d['events'].values() if e['kind'] in {'comment','react','mail_comment'} and e['payload']['post']==p['id'] and not life.deleted(self.d,e)]
        ev.sort(key=lambda e:(datetime.fromisoformat(e['time']).timestamp(),e['id']))
        reacts={ident.current(self.d,e['author']):e['payload']['reaction'] for e in ev if e['kind']=='react'}; comments=[e for e in ev if e['kind'] in {'comment','mail_comment'}]
        row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=(10,5))
        liked=reacts.get(self.d['email'])=='like'
        button(row,('♥' if liked else '♡')+'  '+str(sum(v=='like' for v in reacts.values())),lambda:self.react(p,liked)).pack(side='left')
        button(row,'Комментарий · '+str(len(comments)),lambda:self.comment(p)).pack(side='left',padx=6)
        if own and self.pending(p):button(row,'Поделиться ответами',lambda:self.share_next(p)).pack(side='right')
        for e in comments:
            r=tk.Frame(c,bg=COMMENT,padx=10,pady=7);r.pack(fill='x',pady=3)
            name=(self.d.get('mail_comment_readers',{}).get(e['id'],'Почтовый читатель')+' · без подписи') if e['kind']=='mail_comment' else self.display_name(e['author'])
            label(r,name+'  ·  '+when(e),MUTED,COMMENT,size=10,bold=True).pack(fill='x')
            label(r,e['payload']['text'],bg=COMMENT,wraplength=610).pack(fill='x')
            actions=tk.Frame(r,bg=COMMENT);actions.pack(fill='x')
            if e['kind']=='comment':button(actions,'Ответить',lambda q=e:self.comment(p,q['id'])).pack(side='right')
            if e['kind']=='comment' and ident.own(self.d,e):button(actions,'Удалить',lambda q=e:self.delete_comment(p,q)).pack(side='right',padx=5)
    def render_blocks(self,parent,blocks):
        from PIL import Image,ImageTk
        for b in blocks:
            k=b['type']
            if k=='image':
                try:
                    with Image.open(io.BytesIO(rich.image_bytes(b))) as im:
                        im.thumbnail((680,650));photo=ImageTk.PhotoImage(im.copy(),master=parent)
                    self.photos.append(photo);tk.Label(parent,image=photo,bg=WHITE,bd=0).pack(anchor='center',pady=(5,8))
                except Exception:label(parent,'Не удалось показать изображение.',MUTED).pack(fill='x')
                if b['caption']:label(parent,b['caption'],MUTED,size=10,wraplength=680).pack(fill='x',pady=(0,10))
            elif k in ('link','image_url'):
                row=tk.Frame(parent,bg=WHITE);row.pack(fill='x',pady=6)
                button(row,b['caption'] or b['url'],lambda u=b['url']:webbrowser.open(u)).pack(anchor='w')
                if k=='image_url':button(row,'Показать фото',lambda u=b['url'],r=row:self.preview(u,r)).pack(anchor='w',pady=4)
            else:
                text=b['text']
                if k=='list':text='\n'.join('•  '+line for line in text.splitlines() if line.strip())
                if k=='quote':
                    row=tk.Frame(parent,bg=COMMENT,padx=12,pady=10);row.pack(fill='x',pady=6)
                    label(row,text,bg=COMMENT,wraplength=650,size=12).pack(fill='x')
                else:label(parent,text,wraplength=680,size=18 if k=='heading' else 12,bold=k=='heading').pack(fill='x',pady=(4,8))
    def preview(self,url,parent):
        if not messagebox.askyesno('Внешнее фото','Загрузка изображения с внешнего сайта может сообщить ему твой IP-адрес. Загрузить?',parent=self.root):return
        def task():
            from PIL import Image
            req=urllib.request.Request(url,headers={'User-Agent':'Socialmail/0.3'})
            with urllib.request.urlopen(req,timeout=12) as res:
                if urllib.parse.urlparse(res.geturl()).scheme!='https':raise ValueError('Разрешены только HTTPS-ссылки.')
                if not res.headers.get('Content-Type','').startswith('image/'):raise ValueError('По ссылке нет изображения. Открой её в браузере.')
                data=res.read(8*1024*1024+1)
            if len(data)>8*1024*1024:raise ValueError('Фото больше 8 МБ. Открой его в браузере.')
            im=Image.open(io.BytesIO(data))
            if im.width*im.height>20000000:raise ValueError('Слишком большое изображение.')
            im.thumbnail((640,480));return im.convert('RGB')
        def done(im):
            from PIL import ImageTk
            if parent.winfo_exists():
                photo=ImageTk.PhotoImage(im);self.photos.append(photo);tk.Label(parent,image=photo,bg=WHITE).pack(fill='x',pady=5)
            self.status.set('Фото загружено.')
        self.work('Загружаю фото…',task,done)
    def compose(self,initial=None,album=None):
        if not self.require():return
        w=tk.Toplevel(self.root);w.title('Новая публикация · Socialmail');w.geometry('920x720');w.minsize(790,520);w.configure(bg=WHITE);w.transient(self.root);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=18,pady=15);f.pack(fill='both',expand=True)
        label(f,'Фотоальбом: '+album if album else 'Новая публикация',size=20,bold=True).pack(fill='x')
        label(f,'Добавляй блоки после выбранного, меняй порядок стрелками.',MUTED,size=10).pack(fill='x',pady=(3,4))
        editor=Editor(self,w,f,PALETTES[self.current_theme])
        label(f,'Кто увидит публикацию?',bold=True).pack(fill='x',pady=(8,4))
        choices=[('all',None),('private',None)]+[('group',n) for n in fg.groups(self.d)]
        names=['Все подписчики','Только я']+['Группа: '+n for _,n in choices[2:]]
        audience=ttk.Combobox(f,values=names,state='readonly');audience.pack(fill='x')
        default=('group',self.active_group) if self.active_group else ('all',None)
        audience.current(choices.index(default) if default in choices else 0)
        info=label(f,'',MUTED,wraplength=590);info.pack(fill='x',pady=5)
        shown=[]
        def update_audience(_=None):
            mode,name=choices[audience.current()]
            rs=fg.recipients(self.d,mode,name)
            shown[:]=rs
            text=f'Получателей: {len(rs)}'
            if mode=='private':text='Запись останется только на этом устройстве.'
            elif not rs:text+=' · запись сохранится в выбранной аудитории; историю можно будет отправить позднее.'
            else:text+=' · '+', '.join(rs)
            if mode=='group':text+='\nНазвание группы и список получателей не передаются.'
            info.configure(text=text)
        audience.bind('<<ComboboxSelected>>',update_audience);update_audience()
        def send():
            if not self.require():return
            try:
                mode,name=choices[audience.current()];rs=fg.recipients(self.d,mode,name)
                if rs!=shown:
                    update_audience();messagebox.showinfo('Аудитория','Состав получателей изменился. Проверь список и нажми ещё раз.',parent=w);return
                payload=rich.payload(editor.blocks())
                if album is not None:
                    if not any(b['type']=='image' for b in payload.get('blocks',[])):raise ValueError('Добавь хотя бы одну фотографию.')
                    payload['album']=album
                e=self.store.make('post',payload)
                def done(ok):
                    if rs and not ok:
                        if w.winfo_exists():publish.configure(state='normal')
                        return
                    self.d.setdefault('audiences',{})[e['id']]=ok
                    self.d.setdefault('post_scopes',{})[e['id']]={'mode':mode,'group':name}
                    self.store.record(e)
                    if w.winfo_exists():w.destroy()
                    if album:self.open_albums(self.d['email'],album)
                    else:self.show('feed')
                publish.configure(state='disabled')
                def unlock():
                    if w.winfo_exists():publish.configure(state='normal')
                def check_audience():
                    if fg.recipients(self.d,mode,name)!=rs:raise ValueError('Аудитория изменилась. Проверь получателей и нажми «Опубликовать» снова.')
                if not self.deliver(e,rs,done,'Публикую…',unlock,guard=check_audience):unlock()
            except Exception as ex:messagebox.showerror('Публикация',str(ex),parent=w)
        publish=button(f,'Опубликовать',send,True);publish.pack(anchor='e',pady=8)
        if initial:w.after(120,lambda:editor.add_kind(initial))
    def comment(self,p,parent=None):
        if not self.require():return
        t=simpledialog.askstring('Комментарий','Что хочешь сказать?',parent=self.root)
        if not t or not t.strip():return
        e=self.store.make('comment',{'text':t.strip(),'post':p['id'],'parent':parent},ident.current(self.d,p['author']))
        def done(ok):
            if ok or ident.own(self.d,p):self.store.record(e);self.show(keep=True)
        self.deliver(e,[] if ident.own(self.d,p) else [ident.current(self.d,p['author'])],done)
    def react(self,p,liked):
        if not self.require():return
        e=self.store.make('react',{'post':p['id'],'reaction':'unlike' if liked else 'like'},ident.current(self.d,p['author']))
        def done(ok):
            if ok or ident.own(self.d,p):self.store.record(e);self.show(keep=True)
        self.deliver(e,[] if ident.own(self.d,p) else [ident.current(self.d,p['author'])],done)
    def pending(self,p=None):
        result=[]
        for e in self.d['events'].values():
            if e['kind'] not in {'comment','react','delete_comment','mail_comment'}:continue
            if life.deleted(self.d,e):continue
            post=self.d['events'].get(e['payload']['post'])
            if not post or not ident.own(self.d,post) or life.deleted(self.d,post) or (p and post['id']!=p['id']):continue
            if e['kind']!='mail_comment' and ident.current(self.d,e['target'])!=self.d['email']:continue
            sender=self.d.get('mail_comment_readers',{}).get(e['id']) if e['kind']=='mail_comment' else ident.current(self.d,e['author'])
            rs=[a for a in self.d.get('audiences',{}).get(post['id'],[]) if self.d['followers'].get(a)=='active' and a!=sender and e['id']+'|'+a not in self.d['sent']]
            rs=[a for a in rs if life.may_relay(self.d,e,a) and (not legacy.active(self.d,a) or e['kind'] in {'comment','mail_comment'})]
            if rs:result.append((e,rs))
        return result
    def share_next(self,p=None):
        if self.exclusive or not self.transport:return
        pending=self.pending(p)
        if not pending:return
        e,rs=pending[0];wrapper=e if e['kind']=='mail_comment' else self.store.make('relay',{'event':e})
        def done(ok):
            self.d['sent'].extend(e['id']+'|'+a for a in ok);self.store.save();self.show(keep=True)
        def fail():
            self.d['auto_share']=False;self.store.save();self.show(keep=True)
        self.deliver(wrapper,rs,done,'Передаю комментарий читателям…',fail)
    def directory_permission(self,a):
        if not self.require() or not directory.related(self.d,a):return
        allow=not directory.own_permission(self.d,a)
        msg=('Разрешить '+a+' показывать твой email своим подтверждённым читателям в списке друзей? Это не раскрывает твою почту другим автоматически.' if allow else 'Отозвать разрешение для '+a+'? Ранее отправленные списки останутся у получателей.')
        if not messagebox.askyesno('Видимость моего адреса',msg,parent=self.root):return
        e=self.store.make('friend_permission',{'allow':allow},a)
        def done(ok):
            if ok:self.store.record(e);self.show('friends')
        self.deliver(e,[a],done,'Отправляю разрешение…')
    def view_directory(self,a):
        if not self.ready():return
        w=tk.Toplevel(self.root);w.title('Друзья: '+a);w.geometry('540x480');w.configure(bg=WHITE);w.transient(self.root)
        f=tk.Frame(w,bg=WHITE,padx=20,pady=18);f.pack(fill='both',expand=True)
        label(f,'Друзья пользователя',size=19,bold=True).pack(fill='x')
        self.avatar(f,a,80).pack(anchor='w',pady=4)
        label(f,a,MUTED).pack(fill='x',pady=(3,12))
        snapshot=directory.snapshot(self.d,a)
        if snapshot:
            label(f,'Получен список от '+when(snapshot)+'. Может быть неактуален.',MUTED,wraplength=470).pack(fill='x')
            for grant in snapshot['payload']['permissions']:
                row=tk.Frame(f,bg=WHITE);row.pack(fill='x',pady=4)
                label(row,grant['author'],wraplength=360).pack(side='left')
                def copy(email=grant['author']):
                    self.root.clipboard_clear();self.root.clipboard_append(email)
                button(row,'Копировать',copy).pack(side='right')
            if not snapshot['payload']['permissions']:label(f,'Автор поделился пустым списком.',MUTED).pack(fill='x',pady=8)
        else:label(f,'Автор ещё не поделился списком. Ты можешь попросить его показать разрешённые контакты.',MUTED,wraplength=470).pack(fill='x',pady=8)
        def request():
            if not self.require() or self.d['following'].get(a)!='active':return
            e=self.store.make('friend_list_request',{},a)
            self.deliver(e,[a],lambda ok:self.store.record(e) if ok else None,'Запрашиваю список друзей…')
        button(f,'Запросить / обновить список',request,True).pack(anchor='w',pady=10)
    def share_directory(self,request):
        if not self.require():return
        reader=request['author'];grants=directory.available(self.d,reader)
        w=tk.Toplevel(self.root);w.title('Поделиться списком друзей');w.geometry('540x480');w.configure(bg=WHITE);w.transient(self.root);w.grab_set()
        f=tk.Frame(w,bg=WHITE,padx=20,pady=16);f.pack(fill='both',expand=True)
        label(f,'Показать список друзей',size=18,bold=True).pack(fill='x')
        label(f,'Получатель: '+reader+'\nВыбери контакты, которые разрешили показ своего адреса. Можно отправить пустой список.',MUTED,wraplength=470).pack(fill='x',pady=8)
        box=tk.Listbox(f,selectmode='multiple',exportselection=False,bg=BG,fg=INK,font=FONT);box.pack(fill='both',expand=True)
        for grant in grants:box.insert('end',grant['author'])
        if not grants:label(f,'Нет контактов с разрешением на показ адреса.',MUTED).pack(fill='x',pady=6)
        def send():
            if not self.require():return
            chosen=[grants[i] for i in box.curselection()]
            if len(chosen)>50:messagebox.showwarning('Друзья','Выбери не более 50 контактов.',parent=w);return
            def check():
                if self.d['followers'].get(reader)!='active' or request['id'] in self.d['seen'] or any(x not in directory.available(self.d,reader) for x in chosen):raise ValueError('Разрешения изменились. Открой список заново.')
            try:check()
            except ValueError as ex:messagebox.showwarning('Друзья',str(ex),parent=w);return
            e=self.store.make('friend_list',{'permissions':chosen},reader)
            def done(ok):
                if ok:
                    self.store.record(e);self.d['seen'].append(request['id']);self.store.save()
                    if w.winfo_exists():w.destroy()
                    self.show('friends')
            self.deliver(e,[reader],done,'Отправляю список друзей…',guard=check)
        button(f,'Отправить выбранное',send,True).pack(anchor='e',pady=8)
    def invite_email_reader(self):
        if not self.require():return
        raw=simpledialog.askstring('Пригласить по почте','Email человека, который будет читать записи без приложения:',parent=self.root)
        if not raw:return
        try:
            a=address(raw)
            if not messagebox.askyesno('Приглашение','Отправить одно приглашение на '+a+'? До ответа публикации отправляться не будут.',parent=self.root):return
            if ('email-invite',a) in self.pending_keys:return
            entry=legacy.invite(self.d,a);self.store.save()
            mail=self.transport
            def prepare():
                if self.transport is not mail or legacy.readers(self.d).get(a)!=entry or entry['status']!='pending':raise ValueError('Приглашение отменено.')
                return lambda:mail.send_invitation(a,entry.copy())
            def done(_):
                self.status.set('Приглашение принято почтовым сервером. Ждём ответа.');self.show('friends')
            self.work('Отправляю приглашение…',lambda:mail.send_invitation(a,entry.copy()),done,key=('email-invite',a),prepare=prepare)
        except Exception as ex:messagebox.showerror('Приглашение',str(ex),parent=self.root)
    def cancel_email_invite(self,a):
        if not self.ready():return
        legacy.revoke(self.d,a);self.store.save();self.show('friends')
    def review_email_comment(self,key,approve):
        if not self.ready():return
        try:
            if approve:legacy.approve(self.store,key)
            else:
                self.d.get('email_comments_pending',{}).pop(key,None);self.store.save()
            self.show(keep=True)
        except Exception as ex:messagebox.showwarning('Почтовый комментарий',str(ex),parent=self.root)
    def render_email_requests(self):
        pending=[a for a,e in legacy.readers(self.d).items() if e['status']=='pending']
        if pending:
            c=self.card();label(c,'Приглашения по почте · '+str(len(pending)),size=15,bold=True).pack(fill='x')
            for a in pending:
                row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4)
                label(row,a+' · ждём ответа').pack(side='left')
                button(row,'Отменить',lambda a=a:self.cancel_email_invite(a)).pack(side='right')
        comments=self.d.get('email_comments_pending',{})
        if comments:
            c=self.card();label(c,'Комментарии из почты · '+str(len(comments)),size=15,bold=True).pack(fill='x')
            label(c,'Ответы без цифровой подписи. Одобрение добавляет комментарий к твоей записи; отправить другим читателям можно отдельно.',MUTED,wraplength=680).pack(fill='x',pady=6)
            for key,item in list(comments.items()):
                row=tk.Frame(c,bg=COMMENT,padx=10,pady=8);row.pack(fill='x',pady=5)
                label(row,item['reader']+' · по почте',MUTED,COMMENT,bold=True).pack(fill='x')
                post=self.d['events'].get(item['post'])
                if post:label(row,'К записи: '+post['payload']['text'][:90],MUTED,COMMENT,wraplength=640).pack(fill='x')
                label(row,item['text'],bg=COMMENT,wraplength=640).pack(fill='x',pady=4)
                bar=tk.Frame(row,bg=COMMENT);bar.pack(fill='x')
                button(bar,'Добавить комментарий',lambda k=key:self.review_email_comment(k,True),True).pack(side='right')
                button(bar,'Отклонить',lambda k=key:self.review_email_comment(k,False)).pack(side='right',padx=5)
    def render_friends(self):
        self.title('Друзья','Подписки и личные группы. Никто кроме тебя не видит твои списки.')
        self.group_tabs()
        c=self.card();button(c,'＋ Подписаться на человека',self.follow,True).pack(anchor='w')
        button(c,'＋ Пригласить по обычной почте',self.invite_email_reader).pack(anchor='w',pady=6)
        self.render_email_requests()
        req=self.store.requests();c=self.card();label(c,'Запросы на подписку · '+str(len(req)),size=15,bold=True).pack(fill='x')
        if not req:label(c,'Новых запросов нет.',MUTED).pack(fill='x',pady=5)
        for e in req:
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4);label(row,e['author']).pack(side='left')
            button(row,'Принять',lambda q=e:self.approve(q),True).pack(side='right');button(row,'Отклонить',lambda q=e:self.dismiss(q)).pack(side='right',padx=5)
        requests=life.history_requests(self.d)
        if requests:
            c=self.card();label(c,'Запросы истории · '+str(len(requests)),size=15,bold=True).pack(fill='x')
            for e in requests:
                row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4);label(row,e['author']).pack(side='left')
                button(row,'Выбрать публикации',lambda q=e:self.share_history(q),True).pack(side='right')
                button(row,'Отклонить',lambda q=e:self.dismiss_history(q)).pack(side='right',padx=5)
        directory_requests=directory.requests(self.d)
        if directory_requests:
            c=self.card();label(c,'Запросы списка друзей · '+str(len(directory_requests)),size=15,bold=True).pack(fill='x')
            for e in directory_requests:
                row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4);label(row,e['author']).pack(side='left')
                button(row,'Выбрать контакты',lambda q=e:self.share_directory(q),True).pack(side='right')
                button(row,'Отклонить',lambda q=e:self.dismiss(q)).pack(side='right',padx=4)
        c=self.card();label(c,'Кого я читаю',size=15,bold=True).pack(fill='x')
        people=fg.members(self.d,self.active_group)
        if not people:label(c,'В этом списке пока никого.',MUTED).pack(fill='x',pady=5)
        for a,s in self.d['following'].items():
            if a not in people:continue
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4)
            self.avatar(row,a,34).pack(side='left',padx=(0,8))
            left=tk.Frame(row,bg=WHITE);left.pack(side='left',fill='x',expand=True)
            button(left,self.display_name(a)+(' · ждём подтверждения' if s=='pending' else ''),lambda addr=a:self.open_profile(addr)).pack(anchor='w')
            if self.display_name(a)!=a:label(left,a,MUTED,size=10,wraplength=350).pack(fill='x')
            names=[n for n in fg.groups(self.d) if a in fg.members(self.d,n)]
            if names:label(left,' · '.join(names),MUTED,size=10,wraplength=350).pack(fill='x')
            button(row,'Отписаться',lambda addr=a:self.unfollow(addr)).pack(side='right')
            button(row,'В группы',lambda addr=a:self.edit_contact_groups(addr)).pack(side='right',padx=5)
            if s=='active':
                button(row,'История',lambda addr=a:self.request_history(addr)).pack(side='right')
                button(row,'Друзья',lambda addr=a:self.view_directory(addr)).pack(side='right',padx=4)
                button(left,'Мой адрес: '+('виден' if directory.own_permission(self.d,a) else 'скрыт'),lambda addr=a:self.directory_permission(addr)).pack(anchor='w',pady=3)
        c=self.card();label(c,'Мои читатели',size=15,bold=True).pack(fill='x')
        readers=[a for a in self.d['followers'] if a in people]
        if not readers:label(c,'Пока никого.',MUTED).pack(fill='x',pady=5)
        for a in readers:
            row=tk.Frame(c,bg=WHITE);row.pack(fill='x',pady=4);label(row,a+(' · по почте, без подписи' if legacy.active(self.d,a) else '')).pack(side='left');button(row,'Убрать',lambda addr=a:self.remove_follower(addr)).pack(side='right')
            button(row,'В группы',lambda addr=a:self.edit_contact_groups(addr)).pack(side='right',padx=5)
            if legacy.active(self.d,a):button(row,'История',lambda addr=a:self.share_history(None,reader=addr)).pack(side='right',padx=4)
            elif self.d['followers'].get(a)=='active':button(row,'Мой адрес: '+('виден' if directory.own_permission(self.d,a) else 'скрыт'),lambda addr=a:self.directory_permission(addr)).pack(side='right',padx=4)
    def follow(self):
        if not self.require():return
        a=simpledialog.askstring('Подписка','Почтовый адрес человека',parent=self.root)
        if not a:return
        try:
            a=address(a)
            if ident.current(self.d,a)!=a or a==self.d['email'] or a in self.d['following']:raise ValueError('Этот адрес уже связан с твоим профилем.')
            e=self.store.make('follow',{},a)
            def done(ok):
                if ok:self.d['following'][a]='pending';self.store.record(e);self.show('friends')
            self.deliver(e,[a],done)
        except Exception as ex:messagebox.showerror('Подписка',str(ex),parent=self.root)
    def approve(self,e):
        if not self.require():return
        try:self.store.check(e)
        except Exception as ex:messagebox.showerror('Подписка',str(ex),parent=self.root);return
        a=e['author'];reply=self.store.make('accept',{},a)
        def done(ok):
            if ok:
                self.store.pin(e);legacy.revoke(self.d,a);self.d['followers'][a]='active';self.d['seen'].append(e['id']);self.store.save();self.show('friends')
                profile=social.latest_profile(self.d,self.d['email'])
                if profile and profile['author']==self.d['email']:self.send_profile(profile,[a])
                av=self.avatar_event(self.d['email'])
                if av and av['author']==self.d['email'] and av['payload']['image']:self.send_avatar(av,[a])
        self.deliver(reply,[a],done)
    def dismiss(self,e):
        if not self.ready():return
        if ('send','accept',e['author'],None,None) in self.pending_keys:
            self.status.set('Принятие этого запроса уже в очереди.');return
        self.d['seen'].append(e['id']);self.store.save();self.show('friends')
    def unfollow(self,a):
        if not self.require():return
        if not messagebox.askyesno('Отписка','Перестать читать '+a+'?',parent=self.root):return
        self.d['following'].pop(a,None)
        if a not in self.d['followers']:fg.forget_contact(self.d,a)
        self.store.save();self.show('friends')
        e=self.store.make('unfollow',{},a);self.deliver(e,[a],lambda _:None)
    def remove_follower(self,a):
        if not self.ready():return
        if ('send','accept',a,None,None) in self.pending_keys:
            self.status.set('Принятие подписки ещё выполняется.');return
        if messagebox.askyesno('Читатель','Прекратить отправлять публикации этому человеку?',parent=self.root):
            self.d['followers'].pop(a,None);legacy.revoke(self.d,a)
            if a not in self.d['following']:fg.forget_contact(self.d,a)
            self.d['seen'].extend(e['id'] for e in self.d['events'].values() if e['kind']=='follow' and e['author']==a)
            self.store.save();self.show('friends')
    def render_profile(self):
        self.title('Мой профиль','Твой почтовый адрес — твой адрес в социальной сети.')
        c=self.card();top=tk.Frame(c,bg=WHITE);top.pack(fill='x')
        self.avatar(top,self.d['email'] or 'Я',96).pack(side='left',padx=(0,16))
        info=tk.Frame(top,bg=WHITE);info.pack(side='left',fill='x',expand=True)
        label(info,self.display_name(self.d['email']) if self.d['email'] else 'Почта ещё не подключена',size=18,bold=True).pack(fill='x')
        if self.d['email']:label(info,self.d['email'],MUTED).pack(fill='x')
        profile=social.latest_profile(self.d,self.d['email'])
        if profile and profile['payload']['bio']:label(c,profile['payload']['bio'],wraplength=680).pack(fill='x',pady=8)
        if self.d['email']:
            button(info,'Редактировать профиль',self.edit_profile,True).pack(anchor='w',pady=4)
            if profile:button(info,'Обновить профиль у друзей',self.resend_profile).pack(anchor='w',pady=3)
            button(info,'Выбрать аватар',self.choose_avatar).pack(anchor='w',pady=4)
            button(info,'Фотоальбомы',lambda:self.open_albums()).pack(anchor='w',pady=3)
            if self.avatar_event(self.d['email']):
                button(info,'Убрать аватар',lambda:self.choose_avatar(True)).pack(anchor='w',pady=3)
                button(info,'Обновить аватар у друзей',self.resend_avatar).pack(anchor='w',pady=3)
        label(c,f"Читаю: {len(self.d['following'])}   ·   Читателей: {len(self.d['followers'])}",MUTED).pack(fill='x',pady=8)
        if self.d['email']:button(c,'Скопировать мой адрес',lambda:(self.root.clipboard_clear(),self.root.clipboard_append(self.d['email']))).pack(anchor='w')
        for p in sorted((e for e in self.d['events'].values() if e['kind']=='post' and ident.own(self.d,e) and not life.deleted(self.d,e)),key=lambda e:e['time'],reverse=True):self.post_card(p)
    def export_identity(self,archive=False):
        if not self.ready():return False
        if not self.d.get('email'):
            messagebox.showinfo('Резервная копия','Сначала подключи почту.',parent=self.root);return False
        path=filedialog.asksaveasfilename(parent=self.root,title='Сохранить резервную копию',initialfile='Socialmail.archive' if archive else 'Socialmail.identity',
                                          defaultextension='.archive' if archive else '.identity',filetypes=[('Socialmail','*.archive' if archive else '*.identity'),('Все файлы','*.*')])
        if not path:return False
        if Path(path).resolve()==self.store.path.resolve():
            messagebox.showerror('Резервная копия','Выбери отдельный файл, не state.json.',parent=self.root);return False
        code=simpledialog.askstring('Пароль резервной копии','Придумай отдельный пароль. Длинный пароль надёжнее. Без него восстановить профиль нельзя.',show='*',parent=self.root)
        if code is None:return False
        again=simpledialog.askstring('Пароль резервной копии','Повтори пароль',show='*',parent=self.root)
        if code!=again:
            messagebox.showerror('Резервная копия','Пароли не совпадают.',parent=self.root);return False
        try:
            backup.export_file(self.d,path,code,archive)
            messagebox.showinfo('Резервная копия','Зашифрованная копия сохранена. Храни её отдельно от компьютера и не теряй пароль.',parent=self.root);return True
        except Exception as ex:messagebox.showerror('Резервная копия',str(ex),parent=self.root);return False
    def import_identity(self):
        if not self.account_idle():return
        path=filedialog.askopenfilename(parent=self.root,title='Восстановить профиль',filetypes=[('Socialmail','*.identity *.archive'),('Все файлы','*.*')])
        if not path:return
        code=simpledialog.askstring('Восстановление','Пароль резервной копии',show='*',parent=self.root)
        if code is None:return
        try:restored=backup.import_file(path,code)
        except Exception as ex:messagebox.showerror('Восстановление',str(ex),parent=self.root);return
        if self.d.get('email'):
            if not messagebox.askyesno('Восстановление','Текущий профиль будет заменён, данные не объединяются. Сначала сохраним его полный архив. Продолжить?',parent=self.root):return
            if not self.export_identity(True):return
        if not messagebox.askyesno('Восстановить профиль','Восстановить '+restored['email']+'? После этого подключи почту заново.',parent=self.root):return
        if not self.account_idle():return
        old=self.d.get('email')
        previous=self.d
        self.store.d=restored
        try:self.store.save()
        except Exception as ex:
            self.store.d=previous;messagebox.showerror('Восстановление',str(ex),parent=self.root);return
        if old:
            try:ms.forget(old)
            except Exception:pass
        self.d=restored;self.cfg={};self.transport=None;self.active_group=''
        self.appearance_mode=self.d.get('appearance','system')
        if self.appearance_mode not in MODES:self.appearance_mode='system'
        self.apply_theme();self.status.set('Профиль восстановлен. Подключи почту.');self.show('settings')
    def change_address(self):
        if not self.account_idle():return
        if not self.d.get('email'):return
        if not messagebox.askyesno('Сменить почту','Ключ и контакты сохранятся. Сначала сохрани зашифрованный полный архив. Затем подключи новый ящик. Друзья должны получить подписанное уведомление. Продолжить?',parent=self.root):return
        if not self.export_identity(True):return
        self.settings(migrate=True)
    def notify_move(self):
        if not self.require():return
        item=next((x for x in self.d.get('migration_outbox',[]) if x['remaining']),None)
        if not item:
            messagebox.showinfo('Смена адреса','Нет ожидающих уведомлений.',parent=self.root);return
        rs=item['remaining'][:20]
        if not messagebox.askyesno('Уведомить друзей','Отправить подписанное уведомление этим адресатам?\n'+', '.join(rs),parent=self.root):return
        def done(ok):
            item['remaining']=[a for a in item['remaining'] if a not in ok]
            self.store.save();self.show('settings')
        self.deliver(item['event'],rs,done,'Сообщаю новый адрес…')
    def render_settings(self):
        self.title('Настройки','Все технические параметры находятся здесь, а не в ленте.')
        c=self.card();label(c,'Оформление',size=15,bold=True).pack(fill='x')
        label(c,'Цветовая тема приложения',MUTED).pack(fill='x',pady=(5,8))
        self.theme_var=tk.StringVar(value=self.appearance_mode)
        row=tk.Frame(c,bg=WHITE);row.pack(fill='x')
        for mode,name in MODES.items():
            ttk.Radiobutton(row,text=name,value=mode,variable=self.theme_var,command=self.choose_theme).pack(side='left',padx=(0,16))
        label(c,'Системная тема следует настройкам Windows.',MUTED,wraplength=620).pack(fill='x',pady=(8,0))
        c=self.card();label(c,'Почта',size=15,bold=True).pack(fill='x');label(c,self.d['email'] or 'Нет аккаунта',MUTED).pack(fill='x',pady=5)
        button(c,'Подключить / изменить параметры',self.settings,True).pack(anchor='w',pady=4)
        if self.transport or self.d.get('remember_mail'):button(c,'Отключить и забыть пароль',self.disconnect).pack(anchor='w',pady=4)
        sort_var=tk.BooleanVar(value=self.d.get('sort_socialmail',False))
        def change_sort():
            if not self.ready():sort_var.set(self.d.get('sort_socialmail',False));return
            self.d['sort_socialmail']=sort_var.get();self.store.save()
            if sort_var.get() and self.transport:self.sync()
        tk.Checkbutton(c,text='Перемещать письма Socialmail в отдельную папку',variable=sort_var,command=change_sort,bg=WHITE,fg=INK,activebackground=WHITE,activeforeground=INK,selectcolor=BG,font=FONT,wraplength=620,justify='left').pack(anchor='w',pady=(10,4))
        self.sort_var=sort_var
        label(c,'При обновлении ленты создаётся папка Socialmail и туда перемещаются только проверенные сообщения, уже сохранённые в приложении. Обычные письма не затрагиваются. Лента читает обе папки даже при выключенной сортировке.',MUTED,wraplength=620).pack(fill='x')
        c=self.card();label(c,'Профиль и резервные копии',size=15,bold=True).pack(fill='x')
        label(c,'Зашифрованная резервная копия ключа, подписок и групп. Полный архив также содержит историю. Пароль от почты не сохраняется в файле.',MUTED,wraplength=640).pack(fill='x',pady=6)
        if self.d.get('email'):
            label(c,'ID: '+backup.fingerprint(self.d)[:24],MUTED).pack(fill='x')
            button(c,'Сохранить профиль',self.export_identity,True).pack(anchor='w',pady=3)
            button(c,'Сохранить полный архив',lambda:self.export_identity(True)).pack(anchor='w',pady=3)
            button(c,'Сменить почту',self.change_address).pack(anchor='w',pady=3)
            pending=sum(len(x['remaining']) for x in self.d.get('migration_outbox',[]))
            if pending:button(c,'Уведомить друзей о новом адресе · '+str(pending),self.notify_move,True).pack(anchor='w',pady=3)
        button(c,'Восстановить профиль из файла',self.import_identity).pack(anchor='w',pady=3)
        c=self.card();label(c,'Обсуждения',size=15,bold=True).pack(fill='x')
        v=tk.BooleanVar(value=self.d.get('auto_share',False))
        def change():
            if not self.ready():v.set(self.d.get('auto_share',False));return
            self.d['auto_share']=v.get();self.store.save()
        tk.Checkbutton(c,text='Автоматически передавать комментарии моим читателям',variable=v,command=change,bg=WHITE,fg=INK,activebackground=WHITE,activeforeground=INK,selectcolor=BG,font=FONT,wraplength=620,justify='left').pack(anchor='w',pady=5)
        self.auto_var=v
        label(c,'Только читателям, которым уже доставлен этот пост. Если выключено, ответы передаются только по твоей кнопке под публикацией.',MUTED,wraplength=620).pack(fill='x')
        c=self.card();label(c,'Конфиденциальность',size=15,bold=True).pack(fill='x')
        label(c,'Фото с внешних сайтов загружаются только по твоему запросу. Нет рекламы, рекомендаций и телеметрии. Пароль приложения хранится в Windows только по твоему выбору. Это тестовая версия: сообщения не зашифрованы сквозным шифрованием.',MUTED,wraplength=650).pack(fill='x')
if __name__=='__main__':
    set_app_identity()
    root=tk.Tk();App(root);root.mainloop()
