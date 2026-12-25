"""Native desktop Studio using Tk/ttk, Matplotlib and the C++ engine."""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .model import LIBRARY,add_block,connect,get_spec,model_new,save_model,load_model,compile_model,validate_spec,ident
from .engine import simulate, ROOT
from . import community
from .symbols import icon_for,draw_icon
from .review import design_review

BG="#101924"; PANEL="#172536"; CARD="#203349"; FG="#eaf1fa"; MUTED="#a0b4c8"; ACC="#44c6e9"; PURPLE="#c59aff"
EXAMPLE=ROOT/"examples"/"studio"/"dc_motor_control.json"

class App:
    def __init__(self,root):
        self.root=root;root.title("ENG is easy");root.geometry("1350x850");root.minsize(900,600)
        root.configure(bg=BG)
        self.brand_icon=None
        self.brand_small=None
        assets=ROOT/"studio"/"assets"
        if (assets/"logo.png").is_file():
            self.brand_icon=tk.PhotoImage(file=str(assets/"logo.png"))
            root.iconphoto(True,self.brand_icon)
        if (assets/"logo-small.png").is_file():
            self.brand_small=tk.PhotoImage(file=str(assets/"logo-small.png"))
        self.model=model_new();self.filename=None;self.selection=None;self.pending=None;self.zoom=1.0
        self.drag=None;self.undo=[];self.redo=[];self.result=None;self.tracking_band=None;self.job=None;self.cancel=None;self.queue=queue.Queue()
        self.cursor=None;self.bode_cursor=None;self.closed=False;self.left_visible=True;self.right_visible=True;self.graph_visible=True
        self.swapped=False;self.graph_swapped=False
        self.status=tk.StringVar(value="Ready • double-click a library block to add it")
        self.measure=tk.StringVar(value="Hover a curve to inspect its original sample; click twice for ΔX and ΔY.")
        self.paper=tk.StringVar(value="Millimeter")
        self.setup_style();self.build()
        if EXAMPLE.exists():self.model=load_model(EXAMPLE);self.model["name"]="DC motor control — example";self.refresh_library();self.redraw()
        root.protocol("WM_DELETE_WINDOW",self.close)
        root.after(100,self.poll)
        root.after(250,self.fit)
    def setup_style(self):
        s=ttk.Style(self.root)
        if "clam" in s.theme_names():s.theme_use("clam")
        s.configure(".",font=("DejaVu Sans",10),background=BG,foreground=FG,fieldbackground=CARD)
        s.configure("TFrame",background=BG);s.configure("Panel.TFrame",background=PANEL)
        s.configure("TLabel",background=BG,foreground=FG)
        s.configure("Muted.TLabel",foreground=MUTED);s.configure("Title.TLabel",font=("DejaVu Sans",16,"bold"),foreground=ACC)
        s.configure("TButton",padding=(7,5),background=CARD,foreground=FG)
        s.map("TButton",background=[("active","#305475"),("pressed","#23546b")])
        s.configure("Accent.TButton",background="#16677d",foreground="#ffffff")
        s.configure("TNotebook",background=BG,borderwidth=0)
        s.configure("TNotebook.Tab",padding=(14,7),background=PANEL,foreground=MUTED)
        s.map("TNotebook.Tab",background=[("selected",CARD)],foreground=[("selected",FG)])
        s.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=25)
        s.map("Treeview",background=[("selected","#23546b")],foreground=[("selected","#ffffff")])
        s.configure("TEntry",fieldbackground=CARD,foreground=FG)
        s.configure("TCombobox",fieldbackground=CARD,foreground=FG)
    def button(self,parent,label,fn,accent=False):
        b=ttk.Button(parent,text=label,command=fn,style="Accent.TButton" if accent else "TButton");b.pack(side="left",padx=2);return b
    def build(self):
        top=ttk.Frame(self.root,padding=(12,8));top.pack(fill="x")
        if self.brand_small is not None:ttk.Label(top,image=self.brand_small).pack(side="left",padx=(0,8))
        ttk.Label(top,text="ENG is easy",style="Title.TLabel").pack(side="left");ttk.Label(top,text="   Engineering Studio  •  2.1 alpha",style="Muted.TLabel").pack(side="left")
        ttk.Label(top,text="LOCAL COMPUTATION   /   C++",foreground=ACC).pack(side="right")
        self.tabs=ttk.Notebook(self.root);self.tabs.pack(fill="both",expand=True,padx=7,pady=(0,4))
        self.simtab=ttk.Frame(self.tabs);self.tabs.add(self.simtab,text="Simulation")
        self.bodetab=ttk.Frame(self.tabs);self.tabs.add(self.bodetab,text="Bode analysis")
        self.customtab=ttk.Frame(self.tabs);self.tabs.add(self.customtab,text="Custom blocks")
        self.mltab=ttk.Frame(self.tabs);self.tabs.add(self.mltab,text="ML Studio")
        self.communitytab=ttk.Frame(self.tabs);self.tabs.add(self.communitytab,text="Block Exchange")
        self.tooltab=ttk.Frame(self.tabs);self.tabs.add(self.tooltab,text="Engineering tools")
        self.sim_ui();self.bode_ui();self.custom_ui();self.ml_ui();self.community_ui();self.tools_ui()
        ttk.Label(self.root,textvariable=self.status,anchor="w",padding=(10,5),style="Muted.TLabel").pack(fill="x")
        self.root.bind("<Control-s>",lambda e:self.save());self.root.bind("<Control-z>",lambda e:self.restore(False));self.root.bind("<Control-y>",lambda e:self.restore(True))
    def sim_ui(self):
        toolbar=ttk.Frame(self.simtab,padding=5);toolbar.pack(fill="x")
        for label,fn in [("New",self.new),("Open",self.open),("Save",self.save),("Examples",self.examples),("Undo",lambda:self.restore(False)),("Redo",lambda:self.restore(True)),("Settings",self.settings),("Validate",self.validate),("Design review",self.review_dialog)]:
            self.button(toolbar,label,fn)
        self.runbutton=self.button(toolbar,"▶ Run C++",self.run,True);self.button(toolbar,"■ Stop",self.stop)
        controls=ttk.Frame(self.simtab,padding=(6,2));controls.pack(fill="x")
        for label,fn in [("Library ≡",lambda:self.toggle("left")),("Inspector ≡",lambda:self.toggle("right")),("Scopes ≡",lambda:self.toggle("graph")),("⇄ Swap sides",self.swap),("⇅ Swap scope",self.swap_graph),("Fit view",self.fit),("Zoom +",lambda:self.zoom_by(1.2)),("Zoom −",lambda:self.zoom_by(1/1.2))]:
            self.button(controls,label,fn)
        self.panes=ttk.Panedwindow(self.simtab,orient="horizontal");self.panes.pack(fill="both",expand=True)
        self.left=ttk.Frame(self.panes,padding=7,style="Panel.TFrame")
        self.center=ttk.Panedwindow(self.panes,orient="vertical")
        self.right=ttk.Frame(self.panes,padding=7,style="Panel.TFrame")
        self.panes.add(self.left,weight=0);self.panes.add(self.center,weight=5);self.panes.add(self.right,weight=0)
        ttk.Label(self.left,text="BLOCK LIBRARY",foreground=ACC).pack(anchor="w",pady=(0,5));self.search=tk.StringVar()
        ent=ttk.Entry(self.left,textvariable=self.search,width=25);ent.pack(fill="x");self.search.trace_add("write",lambda *_:self.refresh_library())
        self.tree=ttk.Treeview(self.left,show="tree",selectmode="browse",height=16);self.tree.pack(fill="both",expand=True,pady=6);self.tree.bind("<Double-1>",lambda e:self.add_from_library())
        self.tree.bind("<ButtonPress-1>",self.library_press,add="+")
        self.tree.bind("<ButtonRelease-1>",self.library_release,add="+")
        self.button(self.left,"Add block",self.add_from_library)
        self.canvas_frame=ttk.Frame(self.center,padding=3);self.plot_frame=ttk.Frame(self.center,padding=3)
        self.center.add(self.canvas_frame,weight=3);self.center.add(self.plot_frame,weight=2)
        cwrap=ttk.Frame(self.canvas_frame);cwrap.pack(fill="both",expand=True)
        cwrap.columnconfigure(0,weight=1);cwrap.rowconfigure(0,weight=1)
        self.canvas=tk.Canvas(cwrap,bg="#0b1522",highlightthickness=0,scrollregion=(0,0,2000,1500))
        self.canvas.grid(row=0,column=0,sticky="nsew")
        xs=ttk.Scrollbar(cwrap,orient="horizontal",command=self.canvas.xview);ys=ttk.Scrollbar(cwrap,orient="vertical",command=self.canvas.yview)
        xs.grid(row=1,column=0,sticky="ew");ys.grid(row=0,column=1,sticky="ns");self.canvas.configure(xscrollcommand=xs.set,yscrollcommand=ys.set)
        self.canvas.bind("<Button-1>",self.click_canvas);self.canvas.bind("<B1-Motion>",self.move_canvas);self.canvas.bind("<ButtonRelease-1>",self.release_canvas)
        self.canvas.bind("<Button-2>",lambda e:self.canvas.scan_mark(e.x,e.y));self.canvas.bind("<B2-Motion>",lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1))
        self.canvas.bind("<Button-3>",self.context);self.canvas.bind("<Delete>",lambda e:self.delete_selected())
        self.canvas.bind("<MouseWheel>",lambda e:self.zoom_by(1.1 if e.delta>0 else 1/1.1));self.canvas.bind("<Button-4>",lambda e:self.zoom_by(1.1));self.canvas.bind("<Button-5>",lambda e:self.zoom_by(1/1.1))
        ttk.Label(self.canvas_frame,text="Click output ○ then input ○ to wire  •  drag block to move  •  middle mouse to pan  •  right-click for actions",style="Muted.TLabel").pack(fill="x")
        self.inspector_canvas=tk.Canvas(self.right,bg=PANEL,highlightthickness=0,width=245)
        scroll=ttk.Scrollbar(self.right,orient="vertical",command=self.inspector_canvas.yview)
        scroll.pack(side="right",fill="y");self.inspector_canvas.pack(side="left",fill="both",expand=True)
        self.inspector=ttk.Frame(self.inspector_canvas)
        item=self.inspector_canvas.create_window((0,0),window=self.inspector,anchor="nw")
        self.inspector_canvas.configure(yscrollcommand=scroll.set)
        self.inspector.bind("<Configure>",lambda e:self.inspector_canvas.configure(scrollregion=self.inspector_canvas.bbox("all")))
        self.inspector_canvas.bind("<Configure>",lambda e:self.inspector_canvas.itemconfigure(item,width=e.width))
        self.plot_ui()
        self.refresh_library();self.refresh_inspector();self.redraw()
    def plot_ui(self):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        bar=ttk.Frame(self.plot_frame);bar.pack(fill="x")
        ttk.Label(bar,text="SCOPES",foreground=ACC).pack(side="left",padx=4)
        combo=ttk.Combobox(bar,textvariable=self.paper,values=["Millimeter","Standard","Dark"],state="readonly",width=12);combo.pack(side="left",padx=4);combo.bind("<<ComboboxSelected>>",lambda e:self.draw_plot())
        self.button(bar,"Tracking error",self.tracking_dialog);self.button(bar,"Export CSV",self.export_csv);self.button(bar,"Export graph",self.export_graph);self.button(bar,"1 mm PDF",self.export_paper);self.button(bar,"Detach",self.detach_plot)
        body=ttk.Frame(self.plot_frame);body.pack(fill="both",expand=True)
        self.signals=tk.Listbox(body,selectmode="extended",exportselection=False,width=23,bg=PANEL,fg=FG,selectbackground="#23546b",highlightthickness=0);self.signals.pack(side="left",fill="y",padx=3)
        self.signals.bind("<<ListboxSelect>>",lambda e:self.draw_plot())
        self.fig=Figure(figsize=(6.5,2.8),dpi=100);self.plot_canvas=FigureCanvasTkAgg(self.fig,master=body);self.plot_canvas.get_tk_widget().pack(side="left",fill="both",expand=True)
        ttk.Label(self.plot_frame,textvariable=self.measure,wraplength=1100,style="Muted.TLabel").pack(fill="x")
        self.fig.text(.5,.5,"Run a model to show engineering graphs",ha="center",va="center",color="#688399");self.plot_canvas.draw()
    def reflow(self):
        for pane in list(self.panes.panes()):self.panes.forget(pane)
        order=[(self.right,self.right_visible,0),(self.center,True,5),(self.left,self.left_visible,0)] if self.swapped else [(self.left,self.left_visible,0),(self.center,True,5),(self.right,self.right_visible,0)]
        for pane,visible,weight in order:
            if visible:self.panes.add(pane,weight=weight)
    def reflow_graph(self):
        for pane in list(self.center.panes()):self.center.forget(pane)
        if self.graph_swapped and self.graph_visible:self.center.add(self.plot_frame,weight=2)
        self.center.add(self.canvas_frame,weight=3)
        if not self.graph_swapped and self.graph_visible:self.center.add(self.plot_frame,weight=2)
    def toggle(self,what):
        setattr(self,what+"_visible",not getattr(self,what+"_visible"))
        self.reflow_graph() if what=="graph" else self.reflow()
    def swap(self):self.swapped=not self.swapped;self.reflow()
    def swap_graph(self):self.graph_swapped=not self.graph_swapped;self.reflow_graph()
    def remember(self):
        self.undo.append(copy.deepcopy(self.model));self.undo=self.undo[-40:];self.redo.clear()
    def restore(self,redo):
        source,dest=(self.redo,self.undo) if redo else (self.undo,self.redo)
        if source:
            dest.append(copy.deepcopy(self.model));self.model=source.pop();self.selection=None;self.pending=None;self.refresh_library();self.refresh_inspector();self.redraw()
    def new(self):
        if not messagebox.askyesno("New model","Start a new model? Save current changes manually first."):return
        self.remember();self.model=model_new();self.filename=None;self.selection=None;self.pending=None;self.result=None;self.refresh_library();self.redraw();self.refresh_inspector()
    def open(self,path=None):
        path=path or filedialog.askopenfilename(filetypes=[("Engineering Studio models","*.json"),("All files","*")])
        if not path:return
        try:
            m=load_model(path)
            for b in m["blocks"]:get_spec(m,b["type"])
            self.remember();self.model=m;self.filename=Path(path);self.selection=None;self.pending=None;self.result=None;self.refresh_library();self.refresh_inspector();self.redraw();self.fit();self.status.set(f"Opened {Path(path).name}")
        except Exception as e:messagebox.showerror("Open model",str(e))
    def save(self):
        path=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("Engineering Studio models","*.json")],initialfile=self.filename.name if self.filename else self.model["name"]+".json")
        if path:
            try:save_model(self.model,path);self.filename=Path(path);self.status.set(f"Saved {self.filename}")
            except Exception as e:messagebox.showerror("Save model",str(e))
    def examples(self):
        paths=sorted((ROOT/"examples"/"studio").glob("*.json"))
        popup=tk.Toplevel(self.root);popup.title("Example models")
        for p in paths:ttk.Button(popup,text=p.stem.replace("_"," ").title(),command=lambda p=p:(self.open(p),popup.destroy())).pack(fill="x",padx=10,pady=3)
    def refresh_library(self):
        self.tree.delete(*self.tree.get_children());q=self.search.get().lower();groups={}
        for typ,s in {**LIBRARY,**self.model.get("custom",{})}.items():
            if q and q not in (typ+" "+s["label"]+" "+s.get("category","Custom")).lower():continue
            cat=s.get("category","Custom")
            if cat not in groups:groups[cat]=self.tree.insert("","end",text=cat,open=bool(q))
            self.tree.insert(groups[cat],"end",iid="block:"+typ,text=s["label"])
    def library_press(self,event):
        row=self.tree.identify_row(event.y)
        self.library_drag=row[6:] if row.startswith("block:") else None
    def library_release(self,event):
        typ=getattr(self,"library_drag",None);self.library_drag=None
        if not typ:return
        px,py=self.root.winfo_pointerxy();cx,cy=self.canvas.winfo_rootx(),self.canvas.winfo_rooty()
        if cx<=px<cx+self.canvas.winfo_width() and cy<=py<cy+self.canvas.winfo_height():
            try:
                self.remember();b=add_block(self.model,typ,max(5,self.canvas.canvasx(px-cx)/self.zoom),max(5,self.canvas.canvasy(py-cy)/self.zoom));self.selection=b["id"];self.redraw();self.refresh_inspector()
            except Exception as e:messagebox.showerror("Add block",str(e))
    def add_from_library(self):
        sel=self.tree.selection()
        if not sel or not sel[0].startswith("block:"):return
        try:
            self.remember();b=add_block(self.model,sel[0].split(":",1)[1],90+((len(self.model["blocks"])%5)*235),70+(len(self.model["blocks"])//5)*245)
            self.selection=b["id"];self.redraw();self.refresh_inspector()
        except Exception as e:messagebox.showerror("Add block",str(e))
    def block(self,bid):return next((b for b in self.model["blocks"] if b["id"]==bid),None)
    def dims(self,b):
        s=get_spec(self.model,b["type"])
        icon=icon_for(b["type"],s)
        return (175 if icon else 150), max(70,25+max(len(s["inputs"]),len(s["outputs"]))*22+(37 if icon else 0))
    def port(self,b,kind,name):
        s=get_spec(self.model,b["type"]);w,h=self.dims(b);ports=s["inputs"] if kind=="in" else list(s["outputs"])
        return ((b["x"]+(w if kind=="out" else 0))*self.zoom,(b["y"]+25+ports.index(name)*22)*self.zoom)
    def redraw(self):
        c=self.canvas;c.delete("all");z=self.zoom
        width=max([1600]+[b["x"]+350 for b in self.model["blocks"]])*z;height=max([1200]+[b["y"]+250 for b in self.model["blocks"]])*z
        c.configure(scrollregion=(0,0,width,height))
        spacing=max(15,30*z)
        if width/spacing<400 and height/spacing<400:
            for i in range(int(width/spacing)+1):c.create_line(i*spacing,0,i*spacing,height,fill="#15283b")
            for i in range(int(height/spacing)+1):c.create_line(0,i*spacing,width,i*spacing,fill="#15283b")
        for i,l in enumerate(self.model["links"]):
            a,b=self.block(l["source"]),self.block(l["target"])
            if not a or not b:continue
            try:x,y=self.port(a,"out",l["out"]);u,v=self.port(b,"in",l["in"])
            except Exception:continue
            mid=(x+u)/2 if u>x else max(x,u)+30*z
            c.create_line(x,y,mid,y,mid,v,u,v,fill=ACC,width=max(1.3,1.6*z),arrow="last",tags=("wire",f"wire:{i}"))
        for b in self.model["blocks"]:
            s=get_spec(self.model,b["type"]);w,h=self.dims(b);x,y=b["x"]*z,b["y"]*z;tag="block:"+b["id"]
            color=PURPLE if s.get("category")=="ML" else "#39bda7" if s.get("category")=="Sinks" else ACC
            c.create_rectangle(x,y,x+w*z,y+h*z,fill=PANEL,outline="#fbbf24" if self.selection==b["id"] else color,width=2 if self.selection==b["id"] else 1,tags=(tag,))
            c.create_rectangle(x,y,x+w*z,y+17*z,fill=CARD,outline="",tags=(tag,))
            label=b.get("name",s["label"])
            c.create_text(x+w*z/2,y+9*z,text=label[:28],fill=FG,font=("Arial",max(6,int(9*z)),"bold"),tags=(tag,))
            for kind,ports in (("in",s["inputs"]),("out",list(s["outputs"]))):
                for name in ports:
                    px,py=self.port(b,kind,name);r=max(3.5,5*z);pt=f"port:{kind}:{b['id']}:{name}"
                    c.create_oval(px-r,py-r,px+r,py+r,fill="#fbbf24" if self.pending==(b["id"],name) and kind=="out" else BG,outline=color,width=1.5,tags=(pt,tag))
                    c.create_text(px+(8*z if kind=="in" else -8*z),py,text=name[:18],fill=MUTED,font=("Arial",max(6,int(7.5*z))),anchor="w" if kind=="in" else "e",tags=(tag,))
            icon=icon_for(b["type"],s)
            if icon:
                c.create_line(x+7*z,y+(h-37)*z,x+(w-7)*z,y+(h-37)*z,fill="#34516b",tags=(tag,))
                draw_icon(c,icon,x+w*z/2,y+(h-18)*z,z,color,tag)
            if not icon and not s["inputs"] and len(s["parameters"]) and h>=65:
                k=next(iter(s["parameters"]));v=b.get("params",{}).get(k,s["parameters"][k]);c.create_text(x+w*z/2,y+(h-12)*z,text=f"{k}={v:g}",fill=MUTED,font=("Arial",max(6,int(8*z))),tags=(tag,))
    def click_canvas(self,e):
        self.canvas.focus_set();items=self.canvas.find_withtag("current")
        tags=self.canvas.gettags(items[0]) if items else ()
        port=next((x for x in tags if x.startswith("port:")),None)
        if port:
            _,kind,bid,name=port.split(":",3)
            if kind=="out":self.pending=(bid,name);self.status.set(f"Selected {bid}.{name}; click destination input")
            elif self.pending:
                try:self.remember();connect(self.model,*self.pending,bid,name);self.pending=None;self.status.set("Connection added")
                except Exception as exc:messagebox.showerror("Connection",str(exc))
            else:self.status.set("Click an output port first")
            self.redraw();return
        block=next((x for x in tags if x.startswith("block:")),None)
        if block:
            self.selection=block.split(":",1)[1];b=self.block(self.selection)
            self.drag=(self.canvas.canvasx(e.x)/self.zoom,self.canvas.canvasy(e.y)/self.zoom,b["x"],b["y"],False)
        else:self.selection=None;self.pending=None;self.drag=None
        self.refresh_inspector();self.redraw()
    def move_canvas(self,e):
        if self.drag and self.selection:
            x,y,bx,by,started=self.drag
            if not started:self.remember();self.drag=(x,y,bx,by,True)
            b=self.block(self.selection);b["x"]=max(5,bx+self.canvas.canvasx(e.x)/self.zoom-x);b["y"]=max(5,by+self.canvas.canvasy(e.y)/self.zoom-y);self.redraw()
    def release_canvas(self,e):self.drag=None
    def context(self,e):
        items=self.canvas.find_withtag("current");tags=self.canvas.gettags(items[0]) if items else ()
        wire=next((t for t in tags if t.startswith("wire:")),None);block=next((t for t in tags if t.startswith("block:")),None)
        menu=tk.Menu(self.root,tearoff=0)
        if wire:
            i=int(wire.split(":")[1]);menu.add_command(label="Delete connection",command=lambda:(self.remember(),self.model["links"].pop(i),self.redraw()))
        elif block:
            self.selection=block.split(":")[1];menu.add_command(label="Delete block",command=self.delete_selected);menu.add_command(label="Duplicate block",command=self.duplicate)
        else:menu.add_command(label="Add selected library block",command=self.add_from_library)
        menu.tk_popup(e.x_root,e.y_root)
    def duplicate(self):
        b=self.block(self.selection)
        if b:self.remember();n=add_block(self.model,b["type"],b["x"]+35,b["y"]+35);n["params"]=copy.deepcopy(b["params"]);n["initial"]=copy.deepcopy(b["initial"]);self.selection=n["id"];self.redraw();self.refresh_inspector()
    def delete_selected(self):
        if not self.selection:return
        self.remember();bid=self.selection;self.model["blocks"]=[b for b in self.model["blocks"] if b["id"]!=bid];self.model["links"]=[l for l in self.model["links"] if bid not in (l["source"],l["target"])];self.selection=None;self.redraw();self.refresh_inspector()
    def fit(self):
        if self.model["blocks"]:
            w=max(b["x"]+self.dims(b)[0] for b in self.model["blocks"]);h=max(b["y"]+self.dims(b)[1]+25 for b in self.model["blocks"]);self.zoom=max(.3,min(1.6,(max(400,self.canvas.winfo_width())-20)/w,(max(250,self.canvas.winfo_height())-20)/h))
        else:self.zoom=1
        self.redraw();self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
    def zoom_by(self,k):self.zoom=min(2.5,max(.25,self.zoom*k));self.redraw()
    def refresh_inspector(self):
        for w in self.inspector.winfo_children():w.destroy()
        self.inspector_canvas.yview_moveto(0)
        ttk.Label(self.inspector,text="PROPERTIES",foreground=ACC).pack(anchor="w")
        b=self.block(self.selection)
        if not b:
            ttk.Label(self.inspector,text="Select a block to edit\nparameters and initial states.",style="Muted.TLabel",wraplength=200).pack(pady=12);return
        s=get_spec(self.model,b["type"]);ttk.Label(self.inspector,text=b["id"],font=("DejaVu Sans",11,"bold")).pack(anchor="w",pady=5)
        ttk.Label(self.inspector,text=s.get("description","") or s["category"],wraplength=210,style="Muted.TLabel").pack(anchor="w")
        if b["type"] in {"neural_network","random_forest_demo"}:
            def nn_train():
                self.ml_vars["kind"].set("mlp" if b["type"]=="neural_network" else "forest");self.ml_vars["task"].set("regression");self.tabs.select(self.mltab)
            ttk.Button(self.inspector,text="Train this model type",command=nn_train).pack(fill="x",pady=3)
        name=tk.StringVar(value=b.get("name",s["label"]));ttk.Label(self.inspector,text="Label").pack(anchor="w");ttk.Entry(self.inspector,textvariable=name,width=22).pack(fill="x")
        entries={}
        for group,title in (("params","Parameters"),("initial","Initial states")):
            defaults=s["parameters" if group=="params" else "states"]
            if defaults:ttk.Label(self.inspector,text=title,foreground=ACC).pack(anchor="w",pady=(7,2))
            for k,v in defaults.items():
                var=tk.StringVar(value=str(b[group].get(k,v)));entries[group,k]=var
                ttk.Label(self.inspector,text=k+(" ["+s["units"][k]+"]" if k in s.get("units",{}) else "")).pack(anchor="w")
                ttk.Entry(self.inspector,textvariable=var,width=22).pack(fill="x")
        def apply():
            try:
                vals={(g,k):float(v.get()) for (g,k),v in entries.items()}
                import math
                if not all(math.isfinite(v) for v in vals.values()):raise ValueError("Values must be finite")
                self.remember();b["name"]=name.get()[:80]
                for (g,k),v in vals.items():b[g][k]=v
                self.redraw();self.status.set("Parameters updated")
            except Exception as e:messagebox.showerror("Parameters",str(e))
        ttk.Button(self.inspector,text="Apply",command=apply,style="Accent.TButton").pack(fill="x",pady=8)
    def settings(self):
        win=tk.Toplevel(self.root);win.title("Simulation configuration")
        fields={};cfg={**model_new()["config"],**self.model["config"]}
        for i,(k,label) in enumerate([("solver","Solver"),("start","Start time (s)"),("stop","Stop time (s)"),("step","Fixed / initial step (s)"),("sample","Output interval (s)"),("min_step","Minimum adaptive step"),("max_step","Maximum adaptive step"),("rtol","Relative tolerance"),("atol","Absolute tolerance"),("max_steps","Maximum solver steps"),("error_margin_pct","Tracking margin (%)"),("error_margin_abs","Absolute tracking margin (signal units)")]):
            ttk.Label(win,text=label).grid(row=i,column=0,sticky="w",padx=10,pady=4);var=tk.StringVar(value=str(cfg[k]));fields[k]=var
            if k=="solver":ttk.Combobox(win,textvariable=var,values=["euler","rk4","rk45"],state="readonly").grid(row=i,column=1,padx=10)
            else:ttk.Entry(win,textvariable=var).grid(row=i,column=1,padx=10)
        def apply():
            try:
                new={k:(v.get() if k=="solver" else float(v.get())) for k,v in fields.items()}
                self.remember();self.model["config"].update(new);win.destroy();self.status.set("Solver configuration saved; Validate before Run")
            except Exception as e:messagebox.showerror("Settings",str(e))
        ttk.Button(win,text="Apply",command=apply).grid(row=len(fields),columnspan=2,pady=10)
    def validate(self):
        try:compile_model(self.model);self.status.set("Model graph, expressions, connections and solver settings validated");messagebox.showinfo("Validation","Model passed structural validation. This is not physical-model certification.")
        except Exception as e:messagebox.showerror("Model validation",str(e))
    def review_dialog(self):
        try:
            compile_model(self.model)
            records=design_review(self.model,self.result if getattr(self,"run_model",None)==self.model else None)
        except Exception as e:return messagebox.showerror("Design review — validation required",str(e))
        w=tk.Toplevel(self.root);w.title("Engineering design review");w.geometry("790x500")
        ttk.Label(w,text="Model review • not certification",style="Title.TLabel",padding=10).pack(anchor="w")
        text=self.text_area(w,height=20)
        report="Causal simulation only. No safety or standards compliance verdict.\n\n"+"\n\n".join(f"[{level}] {bid}: {msg}" for level,bid,msg in records)
        text.insert("1.0",report);text.configure(state="disabled",wrap="word")
        def save_review():
            path=filedialog.asksaveasfilename(defaultextension=".txt",filetypes=[("Review report","*.txt")])
            if path:Path(path).write_text(report,encoding="utf-8")
        ttk.Button(w,text="Save review report",command=save_review).pack(anchor="e",padx=10,pady=8)
    def run(self):
        if self.job and self.job.is_alive():return
        try:compile_model(self.model)
        except Exception as e:messagebox.showerror("Model validation",str(e));return
        m=copy.deepcopy(self.model);self.run_model=m;self.cancel=threading.Event();self.runbutton.configure(state="disabled");self.status.set("Compiling/running native C++ simulation…")
        def worker():
            try:self.queue.put(("simulation",simulate(m,self.cancel)))
            except Exception as e:self.queue.put(("sim_error",str(e)))
        self.job=threading.Thread(target=worker,daemon=True);self.job.start()
    def stop(self):
        if self.cancel:self.cancel.set();self.status.set("Cancellation requested…")
    def poll(self):
        if self.closed:return
        try:
            while True:
                kind,value=self.queue.get_nowait()
                if kind=="simulation":
                    self.runbutton.configure(state="normal");self.result=value;self.tracking_band=None;self.signals.delete(0,"end")
                    names=list(value.signals);self.units={}
                    for b in self.run_model["blocks"]:
                        for port,unit in get_spec(self.run_model,b["type"]).get("units",{}).items():self.units[b["id"]+"."+port]=unit
                    for n in names:self.signals.insert("end",n)
                    scopes={b["id"]+".y" for b in self.run_model["blocks"] if b["type"]=="scope"}
                    chosen=[i for i,n in enumerate(names) if n in scopes] or list(range(max(0,len(names)-3),len(names)))
                    for i in chosen:self.signals.selection_set(i)
                    self.draw_plot();self.status.set(f"Completed {len(value.time)} output samples • {value.solver} • {value.diagnostics}")
                elif kind=="sim_error":self.runbutton.configure(state="normal");self.status.set(value);messagebox.showerror("Simulation failed",value)
                elif kind=="ml":self.ml_button.configure(state="normal");self.trained=value;self.ml_result.delete("1.0","end");self.ml_result.insert("1.0",json.dumps({k:v for k,v in value["ml"].items() if k!="verification_fixture"},indent=2));self.status.set("Model trained. Add to project to use native inference.")
                elif kind=="ml_error":self.ml_button.configure(state="normal");messagebox.showerror("ML training",value)
                elif kind=="catalog":self.catalog_button.configure(state="normal");self.refresh_community();self.status.set(f"Refreshed {value} catalog entries (metadata only)")
                elif kind=="catalog_error":self.catalog_button.configure(state="normal");messagebox.showerror("Catalog",value)
                elif kind=="legacy":self.tool_button.configure(state="normal");self.tool_result.delete("1.0","end");self.tool_result.insert("1.0",value)
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def selected_signals(self):
        return [self.signals.get(i) for i in self.signals.curselection()]
    def draw_plot(self):
        if not self.result:return
        from .plots import plot_signals,Cursor
        if self.cursor:self.cursor.disconnect()
        raw=plot_signals(self.fig,self.result,self.selected_signals(),self.paper.get(),getattr(self,"units",{}))
        if self.tracking_band:
            import numpy as np
            reference,response,pct,absolute=self.tracking_band
            if reference in self.selected_signals() and response in self.selected_signals():
                r=np.asarray(self.result.signals[reference]);bound=absolute+abs(r)*pct/100
                self.fig.axes[0].fill_between(self.result.time,r-bound,r+bound,color="#20ad78",alpha=.16,label="Tracking margin")
                self.fig.axes[0].legend(loc="best",fontsize=8)
        self.cursor=Cursor(self.plot_canvas,raw,self.measure.set);self.plot_canvas.draw()
    def tracking_dialog(self):
        if not self.result:return messagebox.showinfo("Tracking analysis","Run a simulation first")
        names=list(self.result.signals)
        if len(names)<2:return messagebox.showinfo("Tracking analysis","Need a reference and a response signal")
        dlg=tk.Toplevel(self.root);dlg.title("Tracking error and acceptance")
        cfg=self.result.config
        chosen=self.selected_signals()
        variables={"reference":tk.StringVar(value=chosen[0] if len(chosen)>=2 else names[0]),"response":tk.StringVar(value=chosen[1] if len(chosen)>=2 else names[-1]),"pct":tk.StringVar(value=str(cfg["error_margin_pct"])),"abs":tk.StringVar(value=str(cfg.get("error_margin_abs",0)))}
        for i,(k,title) in enumerate([("reference","Reference signal"),("response","Response signal"),("pct","Relative margin (%)"),("abs","Absolute margin (signal units)")]):
            ttk.Label(dlg,text=title).grid(row=i,column=0,padx=8,pady=5,sticky="w")
            if k in ("reference","response"):ttk.Combobox(dlg,textvariable=variables[k],values=names,state="readonly",width=32).grid(row=i,column=1,padx=8)
            else:ttk.Entry(dlg,textvariable=variables[k],width=32).grid(row=i,column=1,padx=8)
        def calculate():
            try:
                from .analysis import tracking
                r,y,p,a=variables["reference"].get(),variables["response"].get(),float(variables["pct"].get()),float(variables["abs"].get())
                if r==y:raise ValueError("Select different reference and response signals")
                u1,u2=getattr(self,"units",{}).get(r),getattr(self,"units",{}).get(y)
                if u1 and u2 and u1!=u2:raise ValueError("Reference and response have different units")
                if not u1 or not u2:
                    if not messagebox.askyesno("Confirm units","One or both units are unspecified. Confirm that the reference and response use the same physical unit."):return
                metrics=tracking(self.result,r,y,p,a)
                self.tracking_band=(r,y,p,a);self.signals.selection_clear(0,"end")
                for n in (r,y):self.signals.selection_set(names.index(n))
                self.draw_plot()
                verdict="PASS at sampled points" if metrics["all_samples_within_margin"] else "FAIL at sampled points"
                messagebox.showinfo("Tracking margin",verdict+"\n"+json.dumps(metrics,indent=2))
            except Exception as e:messagebox.showerror("Tracking analysis",str(e))
        ttk.Button(dlg,text="Calculate and plot tolerance band",command=calculate).grid(row=4,columnspan=2,pady=6)
        ttk.Button(dlg,text="Clear plot band",command=lambda:(setattr(self,"tracking_band",None),self.draw_plot(),dlg.destroy())).grid(row=5,columnspan=2,pady=5)
    def export_csv(self):
        if not self.result:return messagebox.showinfo("Export","Run a model first")
        p=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")])
        if p:self.result.export_csv(p);self.status.set(f"Exported {p}")
    def export_graph(self):
        if not self.result:return messagebox.showinfo("Export","Run a model first")
        p=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF vector","*.pdf"),("SVG vector","*.svg"),("PNG","*.png")])
        if p:self.fig.savefig(p,dpi=300,bbox_inches="tight")
    def export_paper(self):
        if not self.result or not self.selected_signals():return messagebox.showinfo("Export","Select simulated signals first")
        from .plots import print_mm_pdf
        p=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("A4 graph paper","*.pdf")])
        if p:print_mm_pdf(p,self.result,self.selected_signals());self.status.set("Exported A4 mm graph paper; print at actual size")
    def detach_plot(self):
        if not self.result:return
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg,NavigationToolbar2Tk
        from .plots import plot_signals,Cursor
        w=tk.Toplevel(self.root);w.title("Engineering Studio • detachable scope");fig=Figure(figsize=(8,5));c=FigureCanvasTkAgg(fig,master=w);c.get_tk_widget().pack(fill="both",expand=True);NavigationToolbar2Tk(c,w);raw=plot_signals(fig,self.result,self.selected_signals(),self.paper.get(),getattr(self,"units",{}));cursor=Cursor(c,raw,self.measure.set,False);w.protocol("WM_DELETE_WINDOW",lambda:(cursor.disconnect(),w.destroy()));c.draw()
    def bode_ui(self):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
        form=ttk.Frame(self.bodetab,padding=10);form.pack(fill="x")
        ttk.Label(form,text="Bode frequency response",style="Title.TLabel").grid(row=0,columnspan=6,sticky="w",pady=(0,8))
        self.bode_vars={}
        for i,(key,label,default) in enumerate([("num","Numerator (descending powers)","1"),("den","Denominator (descending powers)","1, 1"),("lo","Start frequency","0.01"),("hi","Stop frequency","100"),("unit","Frequency unit","rad/s"),("mode","Graph paper","Millimeter")]):
            var=tk.StringVar(value=default);self.bode_vars[key]=var
            ttk.Label(form,text=label).grid(row=1,column=i,sticky="w",padx=3)
            if key in ("unit","mode"):ttk.Combobox(form,textvariable=var,state="readonly",values=["Hz","rad/s"] if key=="unit" else ["Millimeter","Standard","Dark"],width=12).grid(row=2,column=i,sticky="ew",padx=3)
            else:ttk.Entry(form,textvariable=var,width=19).grid(row=2,column=i,sticky="ew",padx=3)
        ttk.Button(form,text="Calculate Bode",command=self.bode_run,style="Accent.TButton").grid(row=3,column=0,columnspan=2,sticky="ew",pady=6)
        ttk.Button(form,text="Export PDF / SVG / PNG",command=self.export_bode).grid(row=3,column=2,columnspan=2,sticky="ew",pady=6)
        self.bode_status=tk.StringVar(value="Hover to inspect linked frequency cursors.")
        ttk.Label(self.bodetab,textvariable=self.bode_status,wraplength=1150).pack(fill="x",padx=10)
        self.bode_fig=Figure(figsize=(9,5),dpi=100);self.bode_canvas=FigureCanvasTkAgg(self.bode_fig,master=self.bodetab);self.bode_canvas.get_tk_widget().pack(fill="both",expand=True)
        self.bode_run()
    def bode_run(self):
        from .plots import plot_bode,Cursor
        try:
            v={k:t.get() for k,t in self.bode_vars.items()}
            def coeff(x):return [float(z) for z in x.replace(","," ").split()]
            if self.bode_cursor:self.bode_cursor.disconnect()
            raw,m=plot_bode(self.bode_fig,coeff(v["num"]),coeff(v["den"]),float(v["lo"]),float(v["hi"]),v["unit"],v["mode"])
            self.bode_cursor=Cursor(self.bode_canvas,raw,self.bode_status.set,True);self.bode_canvas.draw()
            gc,pc=m;self.bode_status.set(f"Grid-estimated gain crossovers (f, phase margin): {[(round(a,5),round(b,4)) for a,b in gc]}  | phase crossovers (f, gain margin): {[(round(a,5),round(b,4)) for a,b in pc]}. Not a stability proof.")
        except Exception as e:messagebox.showerror("Frequency response",str(e))
    def export_bode(self):
        p=filedialog.asksaveasfilename(defaultextension=".pdf",filetypes=[("PDF","*.pdf"),("SVG","*.svg"),("PNG","*.png")])
        if p:self.bode_fig.savefig(p,dpi=300,bbox_inches="tight")
    def text_area(self,parent,height=16):
        frame=ttk.Frame(parent);frame.pack(fill="both",expand=True,padx=8,pady=5)
        frame.rowconfigure(0,weight=1);frame.columnconfigure(0,weight=1)
        w=tk.Text(frame,bg="#0d1826",fg=FG,insertbackground=FG,selectbackground="#23546b",font=("DejaVu Sans Mono",10),relief="flat",height=height,wrap="none",undo=True)
        y=ttk.Scrollbar(frame,orient="vertical",command=w.yview);x=ttk.Scrollbar(frame,orient="horizontal",command=w.xview)
        w.configure(yscrollcommand=y.set,xscrollcommand=x.set);w.grid(row=0,column=0,sticky="nsew");y.grid(row=0,column=1,sticky="ns");x.grid(row=1,column=0,sticky="ew");return w
    def custom_ui(self):
        bar=ttk.Frame(self.customtab,padding=10);bar.pack(fill="x");ttk.Label(bar,text="Equation & conditional blocks",style="Title.TLabel").pack(side="left")
        self.custom_id=tk.StringVar(value="my_protection");ttk.Entry(bar,textvariable=self.custom_id,width=20).pack(side="left",padx=12)
        self.button(bar,"Validate",self.custom_validate);self.button(bar,"Add to current project",self.custom_add,True);self.button(bar,"Import JSON",self.custom_import);self.button(bar,"Export package",self.custom_export)
        ttk.Label(self.customtab,text="Restricted expression language. Use Python-style if/elif/else assignments in the logic field; no imports, eval or arbitrary native code.",wraplength=1100,padding=8).pack(fill="x")
        self.custom_text=self.text_area(self.customtab)
        example={"label":"My thermal protection","category":"Custom","inputs":["temperature","voltage"],"parameters":{"limit":85},"outputs":{"command":"voltage","alarm":"0"},"logic":"if temperature >= limit:\n    command = 0\n    alarm = 1\nelse:\n    command = voltage\n    alarm = 0","units":{"temperature":"°C","voltage":"V","command":"V"},"states":{},"derivatives":{}}
        self.custom_text.insert("1.0",json.dumps(example,indent=2))
    def custom_get(self):
        ident(self.custom_id.get());return validate_spec(json.loads(self.custom_text.get("1.0","end")))
    def custom_validate(self):
        try:self.custom_get();messagebox.showinfo("Custom block","Definition and expressions passed structural validation. Numerical and physical validation still required.")
        except Exception as e:messagebox.showerror("Custom block",str(e))
    def add_custom(self,bid,definition):
        ident(bid);definition=validate_spec(definition)
        if bid in LIBRARY:raise ValueError("Cannot override a built-in block")
        if bid in self.model.get("custom",{}) and not messagebox.askyesno("Replace definition?",f"Replace custom block type {bid}? Existing instances will require compatible ports."):return
        self.remember();self.model.setdefault("custom",{})[bid]=definition;self.refresh_library()
        self.status.set(f"Added {bid} to project library");return True
    def custom_add(self):
        try:self.add_custom(self.custom_id.get(),self.custom_get());self.tabs.select(self.simtab)
        except Exception as e:messagebox.showerror("Custom block",str(e))
    def custom_import(self):
        p=filedialog.askopenfilename(filetypes=[("JSON","*.json")])
        if not p:return
        try:
            if Path(p).stat().st_size>2_000_000:raise ValueError("Block file is too large")
            d=json.loads(Path(p).read_text())
            if "definition" in d:self.custom_id.set(d["id"]);d=d["definition"]
            self.custom_text.delete("1.0","end");self.custom_text.insert("1.0",json.dumps(d,indent=2))
        except Exception as e:messagebox.showerror("Import",str(e))
    def custom_export(self):
        try:
            definition=self.custom_get();license_name=simpledialog.askstring("License","License (e.g. MIT, Apache-2.0, GPL-3.0-only):",initialvalue="MIT")
            if not license_name:return
            author=simpledialog.askstring("Attribution","Contributor name (optional):") or ""
            package=community.make_package(self.custom_id.get(),definition,license_name=license_name,author=author)
            p=filedialog.asksaveasfilename(initialfile=self.custom_id.get()+".json",defaultextension=".json",filetypes=[("Block package","*.json")])
            if p:Path(p).write_text(json.dumps(package,indent=2,ensure_ascii=False));messagebox.showinfo("Exported","Saved local package. Nothing was uploaded. You may review it and submit it to a community repository.")
        except Exception as e:messagebox.showerror("Block export",str(e))
    def ml_ui(self):
        form=ttk.Frame(self.mltab,padding=12);form.pack(fill="x")
        ttk.Label(form,text="Local neural network & random forest",style="Title.TLabel").grid(row=0,columnspan=4,sticky="w",pady=6)
        self.ml_vars={k:tk.StringVar(value=v) for k,v in {"path":"","target":"","features":"","kind":"forest","task":"regression","seed":"42","trees":"12","depth":"4","neurons":"12","id":"trained_model"}.items()}
        for i,(k,l) in enumerate([("path","CSV dataset"),("target","Target column"),("features","Features (comma separated, optional)"),("kind","Model"),("task","Task"),("seed","Random seed"),("trees","Trees (forest)"),("depth","Max tree depth"),("neurons","Hidden neurons (MLP)"),("id","Custom block ID")]):
            ttk.Label(form,text=l).grid(row=i+1,column=0,sticky="w",padx=5,pady=3)
            if k in ("kind","task"):ttk.Combobox(form,textvariable=self.ml_vars[k],values=["forest","mlp"] if k=="kind" else ["regression","binary"],state="readonly",width=30).grid(row=i+1,column=1,sticky="ew")
            else:ttk.Entry(form,textvariable=self.ml_vars[k],width=45).grid(row=i+1,column=1,sticky="ew")
            if k=="path":ttk.Button(form,text="Browse",command=lambda:self.ml_vars["path"].set(filedialog.askopenfilename(filetypes=[("CSV","*.csv")]))).grid(row=i+1,column=2)
        self.ml_button=ttk.Button(form,text="Train on local CSV",command=self.ml_train,style="Accent.TButton");self.ml_button.grid(row=11,column=0,pady=8)
        ttk.Button(form,text="Add trained C++ inference block",command=self.ml_add).grid(row=11,column=1,pady=8)
        ttk.Label(self.mltab,text="Regression or binary classification. Held-out test metrics; small exportable MLP (one tanh hidden layer) and random forest. No pickle or uploaded dataset.",wraplength=1150,padding=8).pack(fill="x")
        self.ml_result=self.text_area(self.mltab,height=12);self.trained=None
    def ml_train(self):
        try:
            v={k:x.get() for k,x in self.ml_vars.items()}
            kwargs=dict(path=v["path"],target=v["target"],features=[n.strip() for n in v["features"].split(",") if n.strip()] or None,kind=v["kind"],task=v["task"],seed=int(v["seed"]),trees=int(v["trees"]),depth=int(v["depth"]),neurons=int(v["neurons"]))
            if not kwargs["path"] or not kwargs["target"]:raise ValueError("Choose a CSV and target column")
        except Exception as e:return messagebox.showerror("Training",str(e))
        self.ml_button.configure(state="disabled");self.status.set("Training local model...")
        def worker():
            try:
                from .ml import train_csv
                self.queue.put(("ml",train_csv(**kwargs)))
            except Exception as e:self.queue.put(("ml_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def ml_add(self):
        if self.trained is None:return messagebox.showinfo("ML","Train a model first")
        try:
            trained=copy.deepcopy(self.trained);trained.get("ml",{}).pop("verification_fixture",None)
            bid=self.ml_vars["id"].get()
            if self.add_custom(bid,trained):
                b=add_block(self.model,bid,90+((len(self.model["blocks"])%5)*235),70+(len(self.model["blocks"])//5)*245)
                self.selection=b["id"];self.redraw();self.refresh_inspector();self.tabs.select(self.simtab)
                self.status.set("Trained model added directly to the diagram; connect its feature ports.")
        except Exception as e:messagebox.showerror("ML",str(e))
    def community_ui(self):
        top=ttk.Frame(self.communitytab,padding=10);top.pack(fill="x");ttk.Label(top,text="Engineering Block Exchange",style="Title.TLabel").pack(side="left")
        self.button(top,"Install local package",self.install_package,True);self.button(top,"Add installed to project",self.use_installed);self.button(top,"Uninstall",self.remove_installed);self.button(top,"Create package",lambda:self.tabs.select(self.customtab))
        ttk.Label(self.communitytab,text="Local registry • user-reviewed JSON equation blocks only. No remote service is preconfigured. No executable plugins are downloaded or run.",wraplength=1100,padding=8).pack(fill="x")
        self.registry_tree=ttk.Treeview(self.communitytab,columns=("id","name","version","license","origin"),show="headings",height=12)
        for k in ("id","name","version","license","origin"):self.registry_tree.heading(k,text=k.title());self.registry_tree.column(k,width=140)
        self.registry_tree.pack(fill="both",expand=True,padx=10,pady=5)
        bar=ttk.Frame(self.communitytab,padding=10);bar.pack(fill="x")
        ttk.Label(bar,text="Optional HTTPS catalog URL:").pack(side="left");self.remote=tk.StringVar();ttk.Entry(bar,textvariable=self.remote,width=60).pack(side="left",fill="x",expand=True,padx=5)
        self.catalog_button=ttk.Button(bar,text="Refresh metadata",command=self.refresh_remote);self.catalog_button.pack(side="left")
        self.refresh_community()
    def refresh_community(self):
        self.registry_tree.delete(*self.registry_tree.get_children())
        try:
            self.packages={p["id"]:p for p in community.installed()}
            for k,p in self.packages.items():self.registry_tree.insert("","end",iid="local:"+k,values=(k,p["definition"]["label"],p["version"],p["license"],"Installed • unverified"))
            for bid,ver,name,sha,license_,desc in community.catalog():self.registry_tree.insert("","end",values=(bid,name,ver,license_,"Catalog only"))
        except Exception as e:self.status.set(f"Registry: {e}")
    def install_package(self):
        p=filedialog.askopenfilename(filetypes=[("JSON block package","*.json")])
        if not p:return
        try:
            if Path(p).stat().st_size>2_000_000:raise ValueError("Package too large")
            package=community.validate_package(json.loads(Path(p).read_text()))
            digest=__import__("hashlib").sha256(community.canonical(package)).hexdigest()
            existing=next((r for r in community.catalog() if r[0]==package["id"] and r[1]==package["version"]),None)
            w=tk.Toplevel(self.root);w.title("Review unverified package");w.geometry("820x600")
            ttk.Label(w,text="Inspect all equations, parameters, license and metadata before installing.",padding=8).pack(fill="x")
            detail=f"SHA-256: {digest}\nCatalog match: {bool(existing and existing[3]==digest)}\n\n"+json.dumps(package,indent=2,ensure_ascii=False)
            viewer=self.text_area(w,height=20);viewer.insert("1.0",detail);viewer.configure(state="disabled",wrap="word")
            def approved():
                try:
                    if not messagebox.askyesno("Explicit approval","Install this unverified equation package? It is not validated for engineering safety."):return
                    community.install(package,approved=True,expected_hash=existing[3] if existing else None);self.refresh_community();w.destroy()
                except Exception as e:messagebox.showerror("Package",str(e))
            bar=ttk.Frame(w,padding=8);bar.pack(fill="x");self.button(bar,"Approve and install",approved,True);self.button(bar,"Cancel",w.destroy)
        except Exception as e:messagebox.showerror("Package",str(e))
    def selected_package(self):
        s=self.registry_tree.selection()
        if not s or not s[0].startswith("local:"):raise ValueError("Select an installed local block")
        return self.packages[s[0][6:]]
    def use_installed(self):
        try:
            p=self.selected_package();self.add_custom(p["id"],p["definition"]);self.tabs.select(self.simtab)
        except Exception as e:messagebox.showerror("Block registry",str(e))
    def remove_installed(self):
        try:
            p=self.selected_package()
            if messagebox.askyesno("Uninstall",f"Remove {p['id']} from local library? Project copies are preserved."):community.remove(p["id"]);self.refresh_community()
        except Exception as e:messagebox.showerror("Block registry",str(e))
    def refresh_remote(self):
        url=self.remote.get().strip()
        if not url:return messagebox.showinfo("Catalog","Enter your community registry HTTPS JSON catalog URL")
        if not messagebox.askyesno("Refresh catalog","Retrieve metadata from this URL? No code or packages will be installed."):return
        self.catalog_button.configure(state="disabled")
        def worker():
            try:self.queue.put(("catalog",community.refresh_catalog(url)))
            except Exception as e:self.queue.put(("catalog_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def tools_ui(self):
        form=ttk.Frame(self.tooltab,padding=10);form.pack(fill="x")
        ttk.Label(form,text="Offline symbolic mathematics",style="Title.TLabel").grid(row=0,columnspan=3,sticky="w",pady=6)
        self.tool_text=tk.StringVar(value="x**2+3*x");self.tool_arg=tk.StringVar(value="x")
        ttk.Label(form,text="Mathematical expression").grid(row=1,column=0,sticky="w")
        ttk.Entry(form,textvariable=self.tool_text,width=70).grid(row=1,column=1,sticky="ew")
        ttk.Label(form,text="Variable").grid(row=2,column=0,sticky="w")
        ttk.Entry(form,textvariable=self.tool_arg,width=16).grid(row=2,column=1,sticky="w")
        self.tool_button=ttk.Button(form,text="Calculate",command=self.tool_run,style="Accent.TButton")
        self.tool_button.grid(row=3,column=1,sticky="w",pady=7)
        ttk.Label(self.tooltab,text="Offline restricted symbolic parser: simplify, differentiate, integrate and LaTeX output.",wraplength=1100,padding=8).pack(fill="x")
        self.tool_result=self.text_area(self.tooltab)
    def tool_run(self):
        payload=json.dumps({"text":self.tool_text.get(),"arg":self.tool_arg.get()})
        self.tool_button.configure(state="disabled")
        def worker():
            try:
                p=subprocess.run([sys.executable,*(["--legacy"] if getattr(sys,"frozen",False) else ["-m","studio.legacy"]),"math",payload],cwd=ROOT,capture_output=True,text=True,timeout=30)
                self.queue.put(("legacy",p.stdout+p.stderr))
            except Exception as e:self.queue.put(("legacy",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def close(self):
        if self.job and self.job.is_alive():
            if not messagebox.askyesno("Close","Cancel the running simulation and close?"):return
            self.stop()
        self.closed=True;self.root.destroy()

def main():
    root=tk.Tk();App(root);root.mainloop()
if __name__=="__main__":main()
