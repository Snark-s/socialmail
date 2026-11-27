# SPDX-License-Identifier: MPL-2.0
"""Native, ordered block editor, without a web server or extra dependencies."""
import tkinter as tk
from tkinter import ttk,filedialog,simpledialog,messagebox
from PIL import Image,ImageTk,ImageGrab
import io
import rich_content as rich

NAMES={'paragraph':'Текст','heading':'Заголовок','quote':'Цитата','list':'Список','image':'Изображение','link':'Ссылка','image_url':'Фото по ссылке'}

class Editor:
    def __init__(self,app,window,parent,palette):
        self.app=app;self.window=window;self.p=palette;self.items=[];self.active=None
        p=palette
        toolbar=tk.Frame(parent,bg=p['WHITE']);toolbar.pack(fill='x',pady=(4,8))
        for kind,title in [('paragraph','＋ Текст'),('heading','H Заголовок'),('quote','❝ Цитата'),('list','≡ Список'),('image','▧ Фото'),('link','Ссылка')]:
            self.button(toolbar,title,lambda k=kind:self.add_kind(k)).pack(side='left',padx=(0,4))
        self.button(toolbar,'Буфер: фото',self.paste_image).pack(side='left',padx=2)
        self.button(toolbar,'Фото URL',lambda:self.add_kind('image_url')).pack(side='left',padx=2)
        frame=tk.Frame(parent,bg=p['BG']);frame.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(frame,bg=p['BG'],highlightthickness=1,highlightbackground=p['LINE'])
        scroll=ttk.Scrollbar(frame,orient='vertical',command=self.canvas.yview);scroll.pack(side='right',fill='y')
        self.canvas.pack(side='left',fill='both',expand=True);self.canvas.configure(yscrollcommand=scroll.set)
        self.body=tk.Frame(self.canvas,bg=p['BG'],padx=16,pady=12)
        self.win=self.canvas.create_window((0,0),window=self.body,anchor='nw')
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.win,width=e.width))
        self.body.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<MouseWheel>',self.wheel)
        self.body.bind('<MouseWheel>',self.wheel)
        self.add({'type':'paragraph','text':''})
    def button(self,parent,text,fn):
        p=self.p
        return tk.Button(parent,text=text,command=fn,bg=p['BUTTON'],fg=p['INK'],activebackground=p['HOVER'],activeforeground=p['INK'],relief='flat',bd=0,padx=8,pady=6,font=('Segoe UI',10),cursor='hand2')
    def wheel(self,e):
        self.canvas.yview_scroll(int(-e.delta/120),'units');return 'break'
    def select(self,item):
        self.active=item
    def add_kind(self,kind):
        try:
            if kind=='image':
                files=filedialog.askopenfilenames(parent=self.window,title='Добавить фотографии',filetypes=[('Изображения','*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff *.gif'),('Все файлы','*.*')])
                if not files:return
                blocks=[rich.encode_image(file) for file in files]
                rich.validate(self.blocks()+blocks)
                for b in blocks:self.add(b)
                return
            elif kind in ('link','image_url'):
                u=simpledialog.askstring(NAMES[kind],'HTTPS-адрес',parent=self.window)
                if not u:return
                if not rich.https(u):raise ValueError('Нужна корректная HTTPS-ссылка.')
                b={'type':kind,'url':u,'caption':''}
            else:b={'type':kind,'text':''}
            self.add(b)
        except Exception as ex:messagebox.showerror('Редактор',str(ex),parent=self.window)
    def paste_image(self):
        try:
            im=ImageGrab.grabclipboard()
            if isinstance(im,list) and im:im=im[0]
            if not isinstance(im,(Image.Image,str)):raise ValueError('В буфере обмена нет изображения.')
            self.add(rich.encode_image(im))
        except Exception as ex:messagebox.showerror('Вставить фото',str(ex),parent=self.window)
    def add(self,block):
        if len(self.items)>=100:raise ValueError('Максимум 100 блоков.')
        p=self.p;k=block['type'];box=tk.Frame(self.body,bg=p['WHITE'],highlightthickness=1,highlightbackground=p['LINE'],padx=12,pady=8)
        item={'block':block.copy(),'frame':box}
        header=tk.Frame(box,bg=p['WHITE']);header.pack(fill='x')
        tk.Label(header,text=NAMES[k].upper(),bg=p['WHITE'],fg=p['MUTED'],font=('Segoe UI',9,'bold')).pack(side='left')
        for name,fn in [('×',lambda:self.remove(item)),('↓',lambda:self.move(item,1)),('↑',lambda:self.move(item,-1))]:
            self.button(header,name,fn).pack(side='right',padx=2)
        if k in ('paragraph','heading','quote','list'):
            font=('Segoe UI',17,'bold') if k=='heading' else ('Segoe UI',12,'italic') if k=='quote' else ('Segoe UI',12)
            tx=tk.Text(box,font=font,height=4 if k in ('paragraph','list') else 2,wrap='word',bg=p['WHITE'],fg=p['INK'],insertbackground=p['INK'],relief='flat',highlightthickness=0,undo=True,padx=5,pady=5)
            tx.pack(fill='x');tx.insert('1.0',block['text'])
            item['text']=tx
            tx.bind('<FocusIn>',lambda e:self.select(item))
            def pasted(e):
                try:tx.clipboard_get()
                except tk.TclError:
                    self.select(item);self.paste_image();return 'break'
            def shortcut(e):
                if e.keycode==86 or e.keysym.lower() in ('v','cyrillic_em'):return pasted(e)
            tx.bind('<Control-KeyPress>',shortcut)
            tx.bind('<Control-v>',pasted);tx.bind('<Control-V>',pasted);tx.bind('<<Paste>>',pasted)
            tx.bind('<MouseWheel>',self.wheel)
            def fit():
                if not tx.winfo_exists():return
                counts=tx.count('1.0','end-1c','displaylines')
                lines=(counts[0] if counts else 0)+1
                height=max(2 if k in ('heading','quote') else 3,min(220,lines+1))
                if int(tx.cget('height'))!=height:tx.configure(height=height)
            def modified(_):
                if tx.edit_modified():
                    tx.edit_modified(False);tx.after_idle(fit)
            tx.edit_modified(False)
            tx.bind('<<Modified>>',modified)
            tx.bind('<Configure>',lambda _:tx.after_idle(fit))
            tx.after_idle(fit)
            if k=='list':tk.Label(box,text='Каждая строка — отдельный пункт',bg=p['WHITE'],fg=p['MUTED'],font=('Segoe UI',9)).pack(anchor='w')
        else:
            if k=='image':
                with Image.open(io.BytesIO(rich.image_bytes(block))) as im:
                    im.thumbnail((540,330));photo=ImageTk.PhotoImage(im.copy(),master=box)
                item['photo']=photo
                tk.Label(box,image=photo,bg=p['WHITE']).pack(anchor='center',pady=6)
            else:
                tk.Label(box,text=block['url'],fg=p['ACCENT'],bg=p['WHITE'],wraplength=570,justify='left',anchor='w',font=('Segoe UI',11)).pack(fill='x',pady=6)
            tk.Label(box,text='Подпись (необязательно)',fg=p['MUTED'],bg=p['WHITE'],font=('Segoe UI',9)).pack(anchor='w')
            ent=ttk.Entry(box);ent.pack(fill='x');ent.insert(0,block.get('caption',''));item['caption']=ent
            ent.bind('<FocusIn>',lambda e:self.select(item))
        box.bind('<Button-1>',lambda e:self.select(item))
        for child in (box,header):child.bind('<MouseWheel>',self.wheel)
        index=self.items.index(self.active)+1 if self.active in self.items else len(self.items)
        self.items.insert(index,item);self.active=item;self.repack()
        if 'text' in item:item['text'].focus_set()
        else:item['caption'].focus_set()
        self.canvas.update_idletasks()
        if index==len(self.items)-1:self.canvas.yview_moveto(1)
    def repack(self):
        for item in self.items:item['frame'].pack_forget()
        for item in self.items:item['frame'].pack(fill='x',pady=(0,10))
    def remove(self,item):
        if item not in self.items:return
        i=self.items.index(item);self.items.remove(item);item['frame'].destroy()
        if self.active is item:self.active=self.items[min(i,len(self.items)-1)] if self.items else None
        if not self.items:self.add({'type':'paragraph','text':''})
    def move(self,item,delta):
        i=self.items.index(item);j=i+delta
        if 0<=j<len(self.items):
            self.items[i],self.items[j]=self.items[j],self.items[i];self.active=item;self.repack()
    def blocks(self):
        out=[]
        for item in self.items:
            b=item['block'].copy()
            if 'text' in item:
                b['text']=item['text'].get('1.0','end-1c').strip()
                if not b['text']:continue
            if 'caption' in item:b['caption']=item['caption'].get().strip()
            out.append(b)
        return out
