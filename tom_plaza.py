"""Local desktop UI; no network or model calls."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import threading
import queue
import json
from tom_activation import Activation
from pathlib import Path
from tom_ceo import CEO
from tom_nexus import Nexus
from tom_academy import Academy, DEPARTMENTS as BOOK_DEPTS
from tom_connect import DEPARTMENTS
import sqlite3
from contextlib import closing

BG='#101116'; PANEL='#191b23'; FG='#eeeef2'; ACC='#ff872d'; MUTED='#a0a4b2'
STATES={'pending':'Onay bekliyor','approved':'Onaylandı','rejected':'Reddedildi','running':'Çalışıyor','completed':'Tamamlandı','failed':'Başarısız'}
class Desk:
    def __init__(self,path):
        self.ceo=CEO(path,1); self.nexus=Nexus(path,1); self.ceo.initialize(1); self.academy=Academy(Path(path)/'academy.db'); self.activation=Activation(self.nexus)
    def suggest(self,text): return self.ceo.suggest(1,text)
    def submit(self,text,depts): return self.ceo.assign(1,text,depts)
    def tasks(self): return self.ceo.ops.briefing(1)['tasks']
    def decide(self,i,yes): return self.ceo.ops.decide(1,i,yes)
    def books(self):
        with closing(sqlite3.connect(self.academy.path)) as c: return c.execute('SELECT project,title,department FROM books ORDER BY title').fetchall()

class LegacyPlaza:
    """Legacy UI retained for compatibility, never instantiated by the launcher."""
    def __init__(self,root,desk):
        self.root=root; self.d=desk; self.busy=False; root.title('TOM PLAZA • Alpha'); root.geometry('1280x780'); root.minsize(950,620); root.configure(bg=BG)
        style=ttk.Style(); style.theme_use('clam'); style.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=32); style.configure('Treeview.Heading',background='#292c36',foreground=FG); style.configure('TCombobox',fieldbackground=FG)
        self.label(root,'◆  TOM PLAZA     /     GENEL MÜDÜRLÜK',22,ACC).pack(anchor='w',padx=24,pady=18)
        body=tk.Frame(root,bg=BG); body.pack(fill='both',expand=True,padx=16,pady=(0,16))
        left=tk.Frame(body,bg=PANEL,width=210); left.pack(side='left',fill='y'); left.pack_propagate(False)
        self.center=tk.Frame(body,bg=BG); self.center.pack(side='left',fill='both',expand=True,padx=16)
        right=tk.Frame(body,bg=PANEL,width=245); right.pack(side='right',fill='y'); right.pack_propagate(False)
        self.label(left,'PLAZA / KATLAR',11,MUTED).pack(anchor='w',padx=12,pady=12)
        for title,fn in [('Zemin  ·  TOM sohbet',self.chat),('11  ·  Görevler ve onaylar',self.tasks),('15  ·  Academy',self.books),('B2  ·  Personel',self.staff),('B2  ·  Sistem ve bağlantılar',self.system)]: self.button(left,title,fn).pack(fill='x',padx=8,pady=3)
        for floor,key in [('14','bobo'),('13','capital'),('10','scout'),('9','commerce'),('7','media'),('4','digital'),('6','ede')]: self.button(left,f'{floor}  ·  {DEPARTMENTS[key]}',lambda k=key:self.tasks(k)).pack(fill='x',padx=8,pady=3)
        self.label(right,'GERÇEK FAALİYETLER',11,ACC).pack(anchor='w',padx=12,pady=12)
        self.activity=tk.Label(right,bg=PANEL,fg=FG,justify='left',anchor='nw',wraplength=220,font=('Segoe UI',10)); self.activity.pack(fill='both',expand=True,padx=12)
        self.chat(); self.refresh()
    def label(self,p,t,size=12,color=FG): return tk.Label(p,text=t,bg=p.cget('bg'),fg=color,font=('Segoe UI',size,'bold'),wraplength=700,justify='left')
    def button(self,p,t,fn): return tk.Button(p,text=t,command=fn,bg='#292c36',fg=FG,activebackground=ACC,activeforeground=BG,relief='flat',padx=10,pady=8,anchor='w')
    def clear(self,title):
        for w in self.center.winfo_children(): w.destroy()
        self.label(self.center,title,22).pack(anchor='w',pady=(8,18))
    def refresh(self):
        rows=self.d.tasks(); self.activity.config(text='\n\n'.join(f'#{i} · {DEPARTMENTS.get(dep,dep)}\n{STATES.get(s,s)}\n{g[:75]}' for i,dep,g,s in rows[:8]) or 'Henüz kayıtlı görev yok.'); self.root.after(2500,self.refresh)
    def chat(self):
        self.clear('TOM ile konuş'); self.label(self.center,'Görev asistanı • Onaylı görevler için canlı model bağlantısı',11,MUTED).pack(anchor='w')
        self.log=tk.Text(self.center,bg=PANEL,fg=FG,wrap='word',relief='flat',font=('Segoe UI',12),padx=18,pady=18); self.log.pack(fill='both',expand=True,pady=12); self.log.insert('end','TOM: Bugün hangi departmanla çalışmak istersin?\n'); self.log.config(state='disabled')
        self.input=tk.Text(self.center,height=4,bg=PANEL,fg=FG,insertbackground=FG,wrap='word',font=('Segoe UI',12)); self.input.pack(fill='x')
        self.button(self.center,'Görevi hazırla  →',self.send).pack(anchor='e',pady=8)
    def send(self):
        goal=self.input.get('1.0','end').strip()
        try: suggestion=self.d.suggest(goal)
        except ValueError: return messagebox.showerror('Görev','1–1500 karakter gir.')
        dialog=tk.Toplevel(self.root); dialog.title('Departman seç'); dialog.configure(bg=PANEL); dialog.transient(self.root); dialog.grab_set(); choices={}
        for k,v in DEPARTMENTS.items():
            choices[k]=tk.BooleanVar(value=k in suggestion['departments']); tk.Checkbutton(dialog,text=v,variable=choices[k],bg=PANEL,fg=FG,selectcolor=BG,activebackground=PANEL,activeforeground=FG).pack(anchor='w',padx=20)
        def save():
            selected=[k for k,v in choices.items() if v.get()]
            if not selected: return messagebox.showerror('Görev','Departman seç.',parent=dialog)
            ids=self.d.submit(goal,selected); dialog.destroy(); self.log.config(state='normal'); self.log.insert('end',f'\nSen: {goal}\nTOM: Görev {ids} onay kuyruğuna kaydedildi. Henüz yürütülmedi.\n'); self.log.config(state='disabled'); self.log.see('end'); self.input.delete('1.0','end')
        self.button(dialog,'Kuyruğa kaydet',save).pack(pady=12)
    def table(self,columns,rows):
        tree=ttk.Treeview(self.center,columns=columns,show='headings');
        for col in columns: tree.heading(col,text=col); tree.column(col,width=110)
        for row in rows: tree.insert('','end',values=row)
        tree.pack(fill='both',expand=True); return tree
    def tasks(self,dep=None):
        self.clear(DEPARTMENTS.get(dep,'Görevler ve onaylar')); tree=self.table(('No','Departman','Görev','Durum'),[(i,DEPARTMENTS.get(d,d),g,STATES.get(s,s)) for i,d,g,s in self.d.tasks() if dep is None or d==dep]); tree.column('Görev',width=300)
        def decide(yes):
            if not tree.selection(): return
            i=int(tree.item(tree.selection()[0],'values')[0]); changed=self.d.decide(i,yes); messagebox.showinfo('Onay','Durum güncellendi; yürütme başlatılmadı.' if changed else 'Görev artık onay beklemiyor.'); self.tasks(dep)
        self.button(self.center,'Seçili görevi onayla',lambda:decide(True)).pack(anchor='w',pady=5); self.button(self.center,'Seçili görevi reddet',lambda:decide(False)).pack(anchor='w')
        def selected():
            return int(tree.item(tree.selection()[0],'values')[0]) if tree.selection() else None
        def show_result():
            i=selected()
            if i is None: return
            r=self.d.activation.result(1,i)
            win=tk.Toplevel(self.root); win.title('Görev sonucu'); t=tk.Text(win,wrap='word',width=90,height=30); t.pack(fill='both',expand=True); t.insert('end',json.dumps(r,ensure_ascii=False,indent=2) if r else 'Henüz sonuç yok.'); t.config(state='disabled')
        def execute():
            i=selected()
            if i is None or self.busy: return
            row=next((r for r in self.d.tasks() if r[0]==i),None)
            if not row or row[3]!='approved': return messagebox.showerror('Görev','Önce görevi onayla.')
            scout=row[1]=='scout'
            if not messagebox.askyesno('Ağ onayı','Görev metni '+('GitHub aramasına' if scout else 'yerel FreeLLMAPI üzerinden model sağlayıcısına')+' gönderilecek. Ücretsiz erişim doğrulanmadı. Devam?'): return
            key='' if scout else simpledialog.askstring('Yerel API','FreeLLMAPI anahtarı (saklanmaz):',show='*')
            if not scout and not key: return
            books=False if scout else messagebox.askyesno('Academy','İlgili default proje kitap alıntılarını da model sağlayıcısına göndermeye izin veriyor musun?')
            self.busy=True; q=queue.Queue()
            def work():
                try: q.put(self.d.activation.run(1,i,approved=True,key=key,use_books=books))
                except Exception as e: q.put({'state':'failed','error':type(e).__name__})
            def poll():
                try: r=q.get_nowait()
                except queue.Empty: return self.root.after(200,poll)
                self.busy=False; messagebox.showinfo('Görev',str(r.get('state'))+' — Sonuçlar görev ekranında.'); self.tasks(dep)
            threading.Thread(target=work,daemon=False).start(); self.root.after(200,poll)
        self.button(self.center,'Onaylı görevi çalıştır',execute).pack(anchor='w',pady=5)
        self.button(self.center,'Görev sonucunu aç',show_result).pack(anchor='w')
    def books(self):
        self.clear('Academy / Kütüphane'); dep=ttk.Combobox(self.center,values=sorted(BOOK_DEPTS),state='readonly'); dep.set('management'); dep.pack(anchor='w'); project=tk.Entry(self.center); project.insert(0,'default'); project.pack(anchor='w',pady=5)
        def upload():
            path=filedialog.askopenfilename(filetypes=[('Kitaplar','*.pdf *.epub *.txt')]);
            if not path or not messagebox.askyesno('Kaynak','Güvendiğin bu dosyayı yerel arşive ekle?'): return
            try: self.d.academy.ingest(path,project.get(),dep.get(),approved=True); self.books()
            except Exception as e: messagebox.showerror('Kitap',str(e))
        self.button(self.center,'Kitap yükle',upload).pack(anchor='w',pady=5); query=tk.Entry(self.center); query.pack(fill='x');
        def search():
            results=self.d.academy.search(project.get(),dep.get(),query.get()); win=tk.Toplevel(self.root); win.title('Kaynak sonuçları'); text=tk.Text(win,wrap='word',width=90,height=30); text.pack(fill='both',expand=True); text.insert('end','\n\n'.join(f"{r['title']} — {r['location']}\n{r['body']}" for r in results) or 'Sonuç yok.'); text.config(state='disabled')
        self.button(self.center,'Kaynaklarda ara',search).pack(anchor='w',pady=5); self.table(('Proje','Kitap','Departman'),self.d.books())
    def staff(self):
        self.clear('Personel sicili'); self.table(('Kimlik','Departman','Yetenek','Durum'),self.d.nexus.staff(1)); self.label(self.center,'Kayıtlı personel gösterilir. Harici ajan kurulumu henüz bağlı değil.',10,MUTED).pack(anchor='w')
    def system(self):
        self.clear('Sistem ve bağlantılar'); r=self.d.nexus.resources(1); self.label(self.center,f"CPU iş parçacığı: {r['cpu_threads']}\nBoş disk: {r['disk_free_bytes']/1024**3:.1f} GB\nEş zamanlı görev sınırı: 1\nRAM / VRAM: ölçülmüyor\nModel, Telegram ve sosyal hesaplar: bağlı değil",13).pack(anchor='w')
DIRECTORATE = "Genel Müdürlük"
NEW_TASK = "Yeni Görev"
BOARD = "Gerçek Görevler"


class Plaza:
    """Demo viewer and local Academy submissions. Decisions stay in the terminal."""
    label = LegacyPlaza.label
    button = LegacyPlaza.button

    def __init__(self, root):
        from mas.tasks.control_center import PAGES, load

        self.root = root
        self.load = load
        self.result = queue.Queue(maxsize=1)
        self.pending = None
        self.page = BOARD
        self.items = {}
        self.links = {}
        root.title("TOM PLAZA  •  Kontrol Merkezi")
        root.geometry("1060x680")
        root.minsize(840, 600)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        top = tk.Frame(root, bg=BG)
        top.pack(fill="x", padx=24, pady=20)
        self.label(top, "TOM PLAZA", 18, ACC).pack(side="left")
        self.label(top, "KONTROL MERKEZİ    /    Onay terminalden", 10, MUTED).pack(side="left", padx=22)
        self.reload = self.button(top, "Yenile", self.refresh)
        self.reload.pack(side="right")
        nav = tk.Frame(root, bg=PANEL)
        nav.pack(side="left", fill="y", padx=(22, 0), pady=(0, 22))
        self.label(nav, "PROJELERİM", 10, MUTED).pack(anchor="w", padx=14, pady=10)
        for page in (BOARD, NEW_TASK, DIRECTORATE, *PAGES):
            if page == PAGES[0]:
                self.label(nav, "DEMO   /   Salt okunur", 10, MUTED).pack(anchor="w", padx=14, pady=10)
            link = self.button(nav, page, lambda name=page: self.show(name))
            link.configure(font=("Segoe UI", 11), width=21)
            link.pack(fill="x", padx=8, pady=3)
            self.links[page] = link
        pane = tk.Frame(root, bg=BG)
        pane.pack(fill="both", expand=True, padx=22, pady=(0, 22))
        self.heading = self.label(pane, "", 17)
        self.heading.pack(anchor="w", pady=(4, 14))
        self.form = AcademyForm(pane, self)
        self.directorate = DirectorateForm(pane, self)
        self.board = TaskBoard(pane, self)
        self.viewer = tk.Frame(pane, bg=PANEL)
        self.viewer.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(self.viewer)
        scroll.pack(side="right", fill="y")
        self.text = tk.Text(self.viewer, wrap="word", bg=PANEL, fg=FG, font=("Segoe UI", 11),
                            relief="flat", padx=18, pady=18, spacing3=4, cursor="arrow",
                            yscrollcommand=scroll.set)
        self.text.pack(fill="both", expand=True)
        scroll.configure(command=self.text.yview)
        self.refresh()

    def show(self, page):
        self.page = page
        form = getattr(self, "form", None)
        board = getattr(self, "board", None)
        if board:
            if page == BOARD:
                board.panel.pack(before=self.viewer, fill="x")
            else:
                board.panel.pack_forget()
        if form:
            if page == NEW_TASK:
                form.panel.pack(before=self.viewer, fill="x")
            else:
                form.panel.pack_forget()
        directorate = getattr(self, "directorate", None)
        if directorate:
            if page == DIRECTORATE:
                directorate.panel.pack(before=self.viewer, fill="x")
            else:
                directorate.panel.pack_forget()
        title = "Genel Durum  /  Gerçek Görevler" if page == BOARD else page
        if board and page not in (BOARD, NEW_TASK, DIRECTORATE):
            title = "Demo  /  " + page
        self.heading.configure(text=title)
        for key, link in self.links.items():
            link.configure(bg=ACC if key == page else "#292c36", fg=BG if key == page else FG)
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        if page == BOARD:
            message = board.message
        elif page == NEW_TASK:
            message = form.message
        elif page == DIRECTORATE:
            message = directorate.message
        else:
            if page not in self.items and self.pending is None and board:
                self.pending = self.root.after(1, self.load_demo)
            message = self.items.get(page, "Kayıtlar okunuyor…")
        self.text.insert("1.0", message)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def refresh(self):
        if self.page == BOARD:
            self.board.request()
            return
        if self.page == NEW_TASK:
            self.form.submit("list")
            return
        if self.page == DIRECTORATE:
            self.directorate.refresh()
            return
        if self.pending is not None:
            return
        self.load_demo()

    def load_demo(self):
        self.items = {}
        self.reload.configure(state="disabled")
        threading.Thread(target=read_pages, args=(self.load, self.result), daemon=True).start()
        self.pending = self.root.after(60, self.poll)
        self.show(self.page)

    def poll(self):
        try:
            self.items = self.result.get_nowait()
        except queue.Empty:
            self.pending = self.root.after(60, self.poll)
            return
        self.pending = None
        self.reload.configure(state="normal")
        self.show(self.page)

    def close(self):
        if getattr(self, "board", None):
            self.board.close()
        if getattr(self, "directorate", None):
            self.directorate.close()
        if getattr(self, "form", None):
            self.form.close()
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.root.destroy()


def directorate_worker(result, action, fields, plan, filters, terminal, selected=None, rank=None):
    from mas.tasks import directorate as api
    try:
        if action == "preview":
            draft, text = api.propose(fields)
            result.put((text + "\nÖnizleme · Henüz kaydedilmedi.", draft, None, False))
            return
        if rank is not None:
            notice = ""
            if action == "record":
                plan = api.save(fields, plan)
                notice = "Kaydedildi."
            elif action in ("generate", "xlsx", "pdf"):
                from mas.tasks import product_engine
                plan = selected.plan
                if selected.entry != api.status(plan):
                    raise PermissionError
                if action == "generate" and selected.entry.can_generate:
                    product_engine.produce(plan.ident)
                    notice = "Üretim tamamlandı. Kalite sonuçlarını inceleyin."
                elif action in selected.entry.exports:
                    terminal.product(plan, action)
                    notice = "Terminalde dosya ve hedefi kontrol edin. Karar sonrası Yenile seçin."
                else:
                    raise PermissionError
            elif action == "recover":
                if selected.entry.network_task:
                    api.resume_network(selected, terminal)
                    result.put(("Ağ izni terminali açıldı. Karar sonrası Yenile seçin.", plan, None, False))
                    return
                api.resume_academy(selected, terminal)
                result.put(("Academy teslim terminali açıldı. Yeni karar sonrası Yenile seçin.", plan, None, False))
                return
            elif action == "launch" and selected.entry.product:
                entry = api.launch(selected.plan, terminal)
                notice = "Yerel taslak hazır." if entry.state == "Tamamlandı" else entry.state
                filters = (filters[0], "Tümü", filters[2])
            elif action == "launch":
                api.launch(selected.plan, terminal)
                result.put(("Terminal açıldı. Karar sonrası Yenile seçin.", plan, None, False))
                return
            elif action in ("priority", "cancel", "retry"):
                api.manage(selected, action, rank)
                notice = {"priority": "Öncelik güncellendi.", "cancel": "İptal edildi.",
                          "retry": "Hazırlandı. Çalıştır ile başlatın."}[action]
            elif action != "list":
                raise ValueError
            try:
                page = api.dashboard(*filters)
            except Exception:
                result.put((notice + " Liste okunamadı. İşlem bitince yenileyin.", None, None, False))
                return
            result.put((notice, plan, page, False))
            return
        if action == "record":
            plan = api.save(fields, plan)
        elif action == "launch":
            if plan.template == api.products.TEAM:
                entry = api.launch(plan, terminal)
                result.put((entry.detail(), plan, None, False))
                return
            api.launch(plan, terminal)
            result.put(("Terminal açıldı. Kararı terminalde verin, ardından Yenile seçin.", plan, None, False))
            return
        elif action == "list":
            plans, more = api.catalog(*filters)
            result.put(("Üst görev seçin." if plans else "Kayıt bulunamadı.", None, (plans, more), False))
            return
        elif action != "status":
            raise ValueError
        entry = api.status(plan)
        message = f"{plan.label()} · {entry.state}\n{entry.detail()}"
        if entry.delivery_ready:
            message += "\nGerçek Görevler → Scout → Teslim onayına dön"
        result.put((message, plan, None, entry.pending))
    except ImportError:
        result.put(("Üretim paketlerini yükleyin. Proje ortamında pip install -r requirements.txt çalıştırın.",
                    None, None, False))
    except Exception:
        if action in ("generate", "xlsx", "pdf"):
            result.put(("Üretim veya dışa aktarım durdu. Kayıtları ve hedefi kontrol edip yenileyin.",
                        None, None, False))
            return
        result.put(("İşlem durdu. Adı, kaynağı, belge değişikliklerini ve mevcut kayıtları kontrol edin. "
                    "Aynı ad veya istek farklı plana bağlanamaz. Listeyi yenileyin.", None, None, False))


def directorate_background(args):
    threading.Thread(target=directorate_worker, args=args, daemon=True).start()


class DirectorateForm:
    def __init__(self, pane, view):
        from mas.tasks import products
        from mas.tasks.directorate import LOCAL, PUBLIC, CROSS, TEAMS, GROUPS, PRIORITIES, LIMIT
        self.view = view
        self.panel = tk.Frame(pane, bg=BG)
        self.result = queue.Queue()
        self.timer = self.plan = None
        self.plans = []
        self.more = False
        self.offset = 0
        self.message = ("Genel Müdürlük 3.0 · Yerel plan için proje adı, Scout ve çoklu plan için public GitHub URL girin.\n"
                        "Forge yalnız statik tarama yapar. E-ticaret ve içerik planlandı. Onaylar terminalden verilir.")
        self.editor = tk.Frame(self.panel, bg=BG)
        self.editor.pack(fill="x")
        self.editor.columnconfigure(1, weight=1)
        self.template = ttk.Combobox(self.editor, values=(LOCAL, PUBLIC, CROSS, products.TEAM), state="readonly")
        self.template.current(0)
        self.inputs = (tk.Entry(self.editor), self.template, tk.Entry(self.editor), tk.Entry(self.editor))
        self.labels = []
        for i, (title, field) in enumerate(zip(("Üst görev adı", "Şablon", "Proje / URL", "Amaç"), self.inputs)):
            self.labels.append(view.label(self.editor, title, 10, MUTED))
            self.labels[-1].grid(row=i, column=0, sticky="w", padx=6)
            field.grid(row=i, column=1, sticky="ew", pady=3)
        actions = tk.Frame(self.editor, bg=BG)
        actions.grid(row=6, columnspan=2, sticky="w")
        self.idea_label = view.label(self.editor, "Seçilen fikir", 10, MUTED)
        self.idea = ttk.Combobox(self.editor, values=products.OPTIONS, state="readonly")
        self.idea.current(0)
        from mas.tasks import product_registry as registry
        self.registry = registry
        self.options = tk.Frame(self.editor, bg=BG)
        self.family = ttk.Combobox(self.options, values=(*registry.FAMILIES, "Serbest fikir"), state="readonly")
        self.theme = ttk.Combobox(self.options, values=tuple(registry.THEMES), state="readonly")
        for title, widget in (("Ürün ailesi", self.family), ("Tema", self.theme)):
            view.label(self.options, title, 10, MUTED).pack(side="left", padx=6)
            widget.current(0)
            widget.pack(side="left", padx=5)
        self.family.bind("<<ComboboxSelected>>", self.change_family)
        self.theme.bind("<<ComboboxSelected>>", self.change_product)
        self.idea.bind("<<ComboboxSelected>>", self.change_product)
        self.template.bind("<<ComboboxSelected>>", self.switch_template)
        self.preview_button = view.button(actions, "Planı önizle", self.preview)
        self.preview_button.pack(side="left")
        self.record = view.button(actions, "Planı kaydet", lambda: self.request("record"))
        self.record.pack(side="left", padx=5)
        self.record.configure(state="disabled")
        self.bar = tk.Frame(self.panel, bg=BG)
        self.bar.pack(fill="x", pady=4)
        self.filter = ttk.Combobox(self.bar, values=TEAMS, state="readonly", width=15)
        self.group = ttk.Combobox(self.bar, values=GROUPS, state="readonly", width=15)
        for field in (self.filter, self.group):
            field.current(0)
            field.pack(side="left", padx=3)
            field.bind("<<ComboboxSelected>>", lambda e: self.listing())
        view.button(self.bar, "Kayıtlı planlar", self.listing).pack(side="left")
        self.back = view.button(self.bar, "‹", lambda: self.listing(self.offset-LIMIT))
        self.forward = view.button(self.bar, "›", lambda: self.listing(self.offset+LIMIT))
        for widget in (self.back, self.forward):
            widget.pack(side="left", padx=2)
            widget.configure(state="disabled")
        view.button(self.bar, "Yeni plan", self.reset).pack(side="right")
        self.monitor = tk.Frame(self.panel, bg=BG)
        cols = ("Üst görev", "Akış", "Öncelik", "Durum", "Son aşama")
        self.table = ttk.Treeview(self.monitor, columns=cols, show="headings", height=5, selectmode="browse")
        for col, size in zip(cols, (156, 74, 75, 120, 210)):
            self.table.heading(col, text=col)
            self.table.column(col, width=size, minwidth=50)
        scroll = ttk.Scrollbar(self.monitor, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        row = tk.Frame(self.monitor, bg=BG)
        row.pack(side="bottom", fill="x", pady=4)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="x", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.choose)
        self.rank = ttk.Combobox(row, values=PRIORITIES, width=8, state="readonly")
        self.rank.current(1)
        self.rank.pack(side="left")
        self.buttons = {}
        for key, title in (("priority", "Önceliği kaydet"), ("cancel", "İptal et"),
                           ("retry", "Tekrar hazırla"), ("launch", "Çalıştır"),
                           ("recover", "Teslim onayına dön")):
            button = view.button(row, title, lambda k=key: self.request(k))
            button.pack(side="left", padx=2)
            self.buttons[key] = button
        self.engine = tk.Frame(self.monitor, bg=BG)
        for key, title in (("generate", "Ürün oluştur"), ("xlsx", "Excel dışa aktar"), ("pdf", "PDF dışa aktar")):
            button = view.button(self.engine, title, lambda k=key: self.request(k))
            button.pack(side="left", padx=2)
            self.buttons[key] = button
        self.lines = {}
        self.disable()

    def change_family(self, event=None):
        from mas.tasks.products import OPTIONS
        titles = [p.title for p in self.registry.REGISTRY.values() if p.family == self.family.get()]
        self.idea.configure(values=titles or OPTIONS)
        self.idea.current(0)
        self.theme.configure(state="readonly" if titles else "disabled")
        self.change_product()

    def change_product(self, event=None):
        self.plan = None
        self.record.configure(state="disabled")
        if self.family.get() == "Serbest fikir":
            self.message = "Kategori ve hedef kitleyi girip fikirleri önizleyin."
            for field in self.inputs[2:]:
                field.configure(state="normal")
                if event is None:
                    field.delete(0, "end")
        else:
            item = self.registry.select(self.idea.get(), self.theme.get())
            for field, value in zip(self.inputs[2:], (item.category, item.audience)):
                field.configure(state="normal")
                field.delete(0, "end")
                field.insert(0, value)
                field.configure(state="readonly")
            self.message = self.registry.preview(item, self.theme.get(), item.audience)
        self.view.show(DIRECTORATE)

    def switch_template(self, event=None):
        from mas.tasks.products import TEAM
        product = self.template.get() == TEAM
        self.plan = None
        self.record.configure(state="disabled")
        self.labels[2].configure(text="Kategori" if product else "Proje / URL")
        self.labels[3].configure(text="Hedef kitle" if product else "Amaç")
        self.options.grid_remove()
        for field in self.inputs[2:]:
            field.configure(state="normal")
            field.delete(0, "end")
        self.preview_button.configure(text="Fikirleri göster" if product else "Planı önizle")
        self.idea_label.grid_remove()
        self.idea.grid_remove()
        if product:
            self.idea_label.grid(row=4, column=0, sticky="w", padx=6)
            self.idea.grid(row=4, column=1, sticky="ew", pady=3)
            self.options.grid(row=5, columnspan=2, sticky="w", pady=4)
            self.idea_label.configure(text="Ürün türü")
            self.change_family()
        else:
            self.message = "Kaynağı ve amacı girip planı önizleyin."
        self.view.show(DIRECTORATE)

    def disable(self):
        for button in self.buttons.values():
            button.configure(state="disabled")

    def reset(self):
        if self.timer is not None:
            return
        self.plan = None
        self.disable()
        self.monitor.pack_forget()
        self.record.configure(state="disabled")
        self.editor.pack(before=self.bar, fill="x")
        self.message = "Yeni plan için alanları doldurup önizleyin."
        self.view.show(DIRECTORATE)

    def preview(self):
        self.request("preview")

    def listing(self, offset=0):
        if self.timer is None:
            self.offset = max(0, offset)
            self.request("list")

    def choose(self, event=None):
        if self.timer is not None or not self.monitor.winfo_manager():
            return
        self.disable()
        keys = self.table.selection()
        item = self.lines.get(keys[0]) if keys else None
        if not item:
            return
        if hasattr(self, "engine"):
            self.engine.pack_forget()
            if item.entry.product and item.entry.state == "Tamamlandı":
                self.engine.pack(side="bottom", fill="x")
                if item.entry.can_generate:
                    self.buttons["generate"].configure(state="normal")
                for fmt in item.entry.exports:
                    self.buttons[fmt].configure(state="normal")
        self.plan = item.plan
        self.rank.set(item.priority)
        self.buttons["priority"].configure(state="normal")
        if item.entry.pending:
            for key in ("cancel", "launch"):
                self.buttons[key].configure(state="normal")
        self.buttons["recover"].configure(text="Ağ onayına dön" if item.entry.network_task
                                          else "Teslim onayına dön")
        available = item.entry.network_task or item.academy_delivery_ready
        self.buttons["recover"].configure(state="normal" if available else "disabled")
        if item.retry:
            self.buttons["retry"].configure(state="normal")
        self.message = self.summary + "\n" + item.detail()
        if self.view.page == DIRECTORATE:
            self.view.show(DIRECTORATE)

    def refresh(self):
        if self.editor.winfo_manager():
            self.preview()
        else:
            self.listing(self.offset)

    def request(self, action):
        if self.timer is not None:
            return
        selected = None
        if action in self.buttons:
            keys = self.table.selection()
            selected = self.lines.get(keys[0]) if keys else None
            if not selected or selected.plan != self.plan:
                return
            if action == "cancel":
                from tkinter import messagebox
                if not messagebox.askyesno("Görevi iptal et", selected.plan.label() + "\nİptal geri alınamaz."):
                    return
        self.action = action
        self.disable()
        for widget in (self.record, self.back, self.forward, self.filter, self.group, self.rank):
            widget.configure(state="disabled")
        from mas.tasks.products import TEAM
        fields = tuple(field.get() for field in self.inputs)
        if fields[1] == TEAM:
            fields += (self.idea.get(),)
            if self.family.get() != "Serbest fikir":
                fields += (self.theme.get(),)
        self.family.configure(state="disabled")
        self.theme.configure(state="disabled")
        self.idea.configure(state="disabled")
        if action == "launch" and selected.entry.product:
            self.group.current(0)
        for field in self.inputs:
            field.configure(state="disabled")
        if action == "record":
            self.offset = 0
            self.filter.set(TEAM if fields[1] == TEAM else "Tümü")
            self.group.current(0)
        filters = (self.filter.get(), self.group.get(), self.offset)
        self.message = "Excel ve PDF oluşturuluyor…" if action == "generate" else "Kontrol ediliyor…"
        self.view.show(DIRECTORATE)
        args = (self.result, action, fields, self.plan, filters, self.view.form.terminal)
        directorate_background((*args, selected, self.rank.get()))
        self.timer = self.panel.after(70, self.poll)

    def poll(self):
        from mas.tasks.directorate import LIMIT
        try:
            self.message, self.plan, page, _ = self.result.get_nowait()
        except queue.Empty:
            self.timer = self.panel.after(70, self.poll)
            return
        self.timer = None
        for field in self.inputs:
            field.configure(state="readonly" if field is self.template else "normal")
        if self.options.winfo_manager() and self.family.get() != "Serbest fikir":
            for field in self.inputs[2:]:
                field.configure(state="readonly")
            self.theme.configure(state="readonly")
        for widget in (self.filter, self.group, self.rank, self.idea, self.family):
            widget.configure(state="readonly")
        self.table.delete(*self.table.get_children())
        self.lines.clear()
        if page is not None:
            lines, more, hidden = page
            self.editor.pack_forget()
            self.engine.pack_forget()
            self.monitor.pack(fill="x")
            self.back.configure(state="normal" if self.offset else "disabled")
            self.forward.configure(state="normal" if more else "disabled")
            self.summary = f"{self.message}  Sayfa {1+self.offset//LIMIT} · {len(lines)} eşleşme"
            if hidden:
                self.summary += f" · {hidden} kayıt doğrulanamadı"
            self.message = self.summary
            for item in lines:
                self.lines[item.plan.ident] = item
                self.table.insert("", "end", iid=item.plan.ident, values=item.columns())
            if self.plan and self.plan.ident in self.lines:
                self.table.selection_set(self.plan.ident)
                self.table.see(self.plan.ident)
                self.choose()
            if self.action == "record":
                for field in (self.inputs[0], self.inputs[2], self.inputs[3]):
                    field.delete(0, "end")
        elif self.action == "preview" and self.plan:
            self.record.configure(state="normal")
        if self.view.page == DIRECTORATE:
            self.view.show(DIRECTORATE)

    def close(self):
        if self.timer is not None:
            self.panel.after_cancel(self.timer)


class TaskBoard:
    def __init__(self, pane, view):
        from mas.tasks import board
        self.api = board
        self.view = view
        self.result = queue.Queue(maxsize=1)
        self.timer = None
        self.offset = 0
        self.entries = {}
        self.message = ""
        self.panel = tk.Frame(pane, bg=BG)
        filters = tk.Frame(self.panel, bg=BG)
        filters.pack(fill="x")
        self.filters = []
        for title, options in (("Bölüm", board.DEPARTMENTS), ("Durum", board.STATES)):
            view.label(filters, title, 10, MUTED).pack(side="left")
            box = ttk.Combobox(filters, values=options, state="readonly", width=16)
            box.current(0)
            box.pack(side="left", padx=(6, 14))
            box.bind("<<ComboboxSelected>>", lambda _: self.request(offset=0))
            self.filters.append(box)
        self.summary = view.label(self.panel, "", 10, MUTED)
        self.summary.pack(anchor="w", pady=6)
        grid = tk.Frame(self.panel)
        grid.pack(fill="x")
        columns = ("Proje", "İstek", "Son durum", "Güncelleme · UTC")
        self.table = ttk.Treeview(grid, columns=columns, show="headings", height=6, selectmode="browse")
        for name, width in zip(columns, (175, 100, 128, 145)):
            self.table.heading(name, text=name, anchor="w")
            self.table.column(name, width=width, minwidth=65)
        scroll = ttk.Scrollbar(grid, command=self.table.yview)
        scroll.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill="x", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select)
        actions = tk.Frame(self.panel, bg=BG)
        actions.pack(fill="x", pady=8)
        self.previous = view.button(actions, "Önceki", lambda: self.request(offset=self.offset-board.LIMIT))
        self.next = view.button(actions, "Sonraki", lambda: self.request(offset=self.offset+board.LIMIT))
        self.resume = view.button(actions, "Terminalde devam et", self.continue_task)
        self.delivery = view.button(actions, "Teslim onayına dön", self.return_delivery)
        self.previous.pack(side="left")
        self.next.pack(side="left", padx=6)
        self.resume.pack(side="right")
        self.delivery.pack(side="right", padx=6)

    def return_delivery(self):
        keys = self.table.selection()
        row = self.entries.get(keys[0]) if keys else None
        if row and row.scout and row.delivery_ready:
            self.request(selected=row, delivery=True)

    def continue_task(self):
        selected = self.table.selection()
        row = self.entries.get(selected[0]) if selected else None
        if row and not row.product and (row.pending or row.network_task):
            self.request(selected=row)

    def request(self, offset=None, selected=None, delivery=False):
        if self.timer is not None:
            return
        if offset is not None:
            self.offset = max(0, offset)
        filters = (*[box.get() for box in self.filters], self.offset)
        self.keep = self.table.selection()
        self.entries.clear()
        self.table.delete(*self.table.get_children())
        for widget in (*self.filters, self.previous, self.next, self.resume, self.delivery):
            widget.configure(state="disabled")
        self.message = ""
        self.summary.configure(text="Kontrol ediliyor…")
        self.view.show(BOARD)
        args = (self.result, filters, self.view.form.terminal, selected, delivery)
        threading.Thread(target=self.api.work, args=args, daemon=True).start()
        self.timer = self.panel.after(80, self.poll)

    def poll(self):
        try:
            rows, more, message = self.result.get_nowait()
        except queue.Empty:
            self.timer = self.panel.after(80, self.poll)
            return
        self.timer = None
        for box in self.filters:
            box.configure(state="readonly")
        if self.offset:
            self.previous.configure(state="normal")
        if more:
            self.next.configure(state="normal")
        self.summary.configure(text=f"Sayfa {1+self.offset//self.api.LIMIT}   ·   {message}")
        for row in rows:
            self.entries[row.ident] = row
            status = "Doğrulandı" if row.receipt and row.state == "Tamamlandı" else row.state
            self.table.insert("", "end", iid=row.ident,
                              values=(row.project, row.ident[:10], status, row.updated))
        if rows:
            key = self.keep[0] if self.keep and self.keep[0] in self.entries else rows[0].ident
            self.table.selection_set(key)
            self.table.see(key)
            self.select()

    def select(self, event=None):
        keys = self.table.selection()
        if not keys or keys[0] not in self.entries:
            return
        row = self.entries[keys[0]]
        self.message = row.detail()
        if getattr(self, "network_mode", False) != bool(row.network_task):
            self.network_mode = bool(row.network_task)
            self.resume.configure(text="Ağ onayına dön" if self.network_mode else "Terminalde devam et")
        self.resume.configure(state="normal" if not row.product and (row.pending or row.network_task) else "disabled")
        if hasattr(self, "delivery"):
            self.delivery.configure(state="normal" if row.scout and row.delivery_ready else "disabled")
        if self.view.page == BOARD:
            self.view.show(BOARD)

    def close(self):
        if self.timer is not None:
            self.panel.after_cancel(self.timer)


class AcademyForm:
    def __init__(self, pane, view):
        from mas.tasks.submission import Terminal
        self.view = view
        self.terminal = Terminal()
        self.result = queue.Queue(maxsize=1)
        self.timer = self.saved = None
        self.message = "Proje adını girin. Kayıtları görmek için Yenile seçin."
        self.panel = tk.Frame(pane, bg=BG)
        self.kind = ttk.Combobox(self.panel, values=("Academy", "Scout · Herkese açık GitHub"),
                                 state="readonly", width=32)
        self.kind.current(0)
        self.kind.pack(anchor="w", pady=(0, 6))
        self.kind.bind("<<ComboboxSelected>>", self.change_kind)
        self.source_label = view.label(self.panel, "Proje adı  ·  .tom-review/inbox/ altındaki TXT veya MD klasörü",
                                       10, MUTED)
        self.source_label.pack(anchor="w")
        self.project = tk.Entry(self.panel, font=("Segoe UI", 11))
        self.project.pack(fill="x", pady=(4, 10))
        self.goal_label = view.label(self.panel,
                                     "Amaç  ·  Yerel kayıtta saklanır. Standart incelemeyi değiştirmez.",
                                     10, MUTED)
        self.goal_label.pack(anchor="w")
        self.goal = tk.Text(self.panel, height=3, font=("Segoe UI", 11), wrap="word")
        self.goal.pack(fill="x", pady=4)
        row = tk.Frame(self.panel, bg=BG)
        row.pack(fill="x", pady=(6, 12))
        self.save = view.button(row, "Görev Oluştur", lambda: self.submit("save"))
        self.start = view.button(row, "İncelemeyi başlat", lambda: self.submit("start"))
        self.save.pack(side="left")
        self.start.pack(side="left", padx=10)
        self.start.configure(state="disabled")

    def change_kind(self, event=None):
        scout = self.kind.current() == 1
        self.saved = None
        self.start.configure(state="disabled")
        self.project.delete(0, "end")
        self.goal.delete("1.0", "end")
        self.source_label.configure(text="Public GitHub URL  ·  https://github.com/owner/repo"
                                    if scout else "Proje adı  ·  .tom-review/inbox/ altındaki TXT veya MD klasörü")
        self.goal_label.configure(text="Amaç (isteğe bağlı)  ·  Yalnız yerel özeti saklanır."
                                  if scout else "Amaç  ·  Yerel kayıtta saklanır. Standart incelemeyi değiştirmez.")
        self.message = ("Kayıt sırasında bağlantı kurulmaz. Meta bilgileri, commit içeriği ve teslim "
                        "için terminalde ayrı ayrı izin verilir." if scout else
                        "Proje adını girin. Kayıtları görmek için Yenile seçin.")
        self.view.show(NEW_TASK)

    def submit(self, action):
        if self.timer is not None:
            return
        project = self.project.get()
        goal = self.goal.get("1.0", "end-1c")
        if action == "save":
            self.saved = None
        self.kind.configure(state="disabled")
        for widget in (self.save, self.start, self.project, self.goal):
            widget.configure(state="disabled")
        self.message = "Yerel kayıtlar kontrol ediliyor…"
        self.view.show(NEW_TASK)
        args = (self.result, self.terminal, action, project, goal, self.saved)
        worker = scout_worker if self.kind.current() == 1 else submission_worker
        threading.Thread(target=worker, args=args, daemon=True).start()
        self.timer = self.panel.after(80, self.poll)

    def poll(self):
        try:
            self.message, self.saved = self.result.get_nowait()
        except queue.Empty:
            self.timer = self.panel.after(80, self.poll)
            return
        self.timer = None
        self.kind.configure(state="readonly")
        for widget in (self.save, self.project, self.goal):
            widget.configure(state="normal")
        if self.saved:
            self.start.configure(state="normal")
        if self.view.page == NEW_TASK:
            self.view.show(NEW_TASK)

    def close(self):
        if self.timer is not None:
            self.panel.after_cancel(self.timer)


def scout_worker(result, terminal, action, url, goal, saved):
    from mas.tasks import scout_ui as scout
    try:
        plan = scout.plan(url, goal)
        if action == "start" and saved:
            terminal.scout(saved, plan)
            message = "Terminal açıldı. Üç ayrı izin gerekir. Gerçek Görevler ekranını yenileyin."
            saved = None
        elif action in ("list", "save"):
            if action == "save":
                saved = scout.save(url, goal)
            root = scout.sub.workspace()
            with scout.sub.reader(root) as db:
                row = db.execute("""SELECT id FROM tasks WHERE project=? AND version=?
                                    AND kind='scout.resolve' LIMIT 1""", plan[0]).fetchone()
                if not row:
                    raise ValueError
                item = scout.entry(db, root, row[0])
            message = ("Yerel kayıt · Ağ isteği yapılmadı.\n" if action == "save" else "") + item.detail()
            saved = item.ident if item.pending else None
        else:
            raise ValueError
    except Exception:
        message = ("Scout işlemi yapılamadı. URL biçimini ve açık terminali kontrol edin. "
                   "Kayıtları Gerçek Görevler ekranından inceleyin.")
        saved = None
    result.put((message, saved))


def submission_worker(result, terminal, action, project, goal, saved):
    from mas.tasks import submission
    try:
        if action == "save":
            saved = submission.save(project, goal)
            message = ("Kayıt hazır. Bu işlem incelemeyi başlatmadı.\n"
                       + submission.history(project, saved))
        elif action == "start" and saved:
            terminal.start(project, goal, saved)
            message = "Terminal açıldı. Onay terminalden verilir. Sonucu görmek için Yenile seçin."
            saved = None
        elif action == "list":
            message = submission.history(project)
        else:
            raise ValueError
    except Exception:
        message = ("İşlem yapılamadı. Projeyi, belgeleri ve açık terminali kontrol edin. "
                   "Amaç veya belgeler değiştiyse yeniden kaydedin. Teslim kararları tekrarlanmaz.")
        saved = None
    result.put((message, saved))


def read_pages(loader, result):
    # The worker never receives Tk objects.
    result.put(loader())


if __name__ == "__main__":
    root = tk.Tk()
    Plaza(root)
    root.mainloop()
