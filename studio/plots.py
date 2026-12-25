"""Engineering plot styling, Bode analysis, and sample-based mouse tracking."""
import numpy as np
from matplotlib.figure import Figure
from matplotlib.ticker import AutoMinorLocator,MaxNLocator,LogLocator,MultipleLocator,NullFormatter,FuncFormatter

def style_axes(ax,mode="Millimeter",logx=False,logy=False):
    dark=mode=="Dark"
    ax.set_facecolor("#111b2b" if dark else "#fffaf1" if mode=="Millimeter" else "white")
    if logx: ax.set_xscale("log");ax.xaxis.set_major_locator(LogLocator(base=10));ax.xaxis.set_minor_locator(LogLocator(base=10,subs=np.arange(2,10)));ax.xaxis.set_minor_formatter(NullFormatter())
    else:ax.xaxis.set_major_locator(MaxNLocator(steps=[1,2,2.5,5,10]));ax.xaxis.set_minor_locator(AutoMinorLocator(10 if mode=="Millimeter" else 5))
    if logy: ax.set_yscale("log");ax.yaxis.set_major_locator(LogLocator(base=10));ax.yaxis.set_minor_locator(LogLocator(base=10,subs=np.arange(2,10)));ax.yaxis.set_minor_formatter(NullFormatter())
    else:ax.yaxis.set_major_locator(MaxNLocator(steps=[1,2,2.5,5,10]));ax.yaxis.set_minor_locator(AutoMinorLocator(10 if mode=="Millimeter" else 5))
    ax.grid(True,which="major",color="#87545b" if mode=="Millimeter" else "#526176" if dark else "#b5bfca",linewidth=.65,alpha=.8)
    ax.grid(True,which="minor",color="#d18b96" if mode=="Millimeter" else "#334155" if dark else "#dfe5ed",linewidth=.3,alpha=.65)
    if dark:
        ax.tick_params(colors="#e0e7f3");ax.xaxis.label.set_color("#e0e7f3");ax.yaxis.label.set_color("#e0e7f3");ax.title.set_color("#e0e7f3")
        for spine in ax.spines.values():spine.set_color("#526176")

def peak_indices(y,max_points=6000):
    n=len(y)
    if n<=max_points:return np.arange(n)
    edges=np.linspace(0,n,max_points//2+1,dtype=int);idx=[0,n-1]
    for a,b in zip(edges[:-1],edges[1:]):
        if b>a:
            seg=y[a:b];idx.extend((a+int(np.argmin(seg)),a+int(np.argmax(seg))))
    return np.array(sorted(set(idx)))

def plot_signals(fig,result,signals,mode="Millimeter",units=None):
    fig.clear();ax=fig.add_subplot(111);x=np.asarray(result.time)
    style_axes(ax,mode);fig.patch.set_facecolor("#111b2b" if mode=="Dark" else "#ffffff")
    raw=[]
    for name in signals:
        y=np.asarray(result.signals[name]);idx=peak_indices(y)
        label=name+(f" [{units[name]}]" if units and units.get(name) else "")
        line,=ax.plot(x[idx],y[idx],label=label,lw=1.6)
        raw.append((ax,line,x,y,label))
    ax.set_title("Simulation response");ax.set_xlabel("Time (s)");ax.set_ylabel("Value (native units)")
    if raw:ax.legend(loc="best",fontsize=8)
    fig.tight_layout();return raw

def bode_values(num,den,lo,hi,count=1200,unit="rad/s"):
    if not (lo>0 and hi>lo and 3<=count<=100000):raise ValueError("Frequency range must satisfy 0 < start < stop")
    num=np.asarray(num,dtype=float);den=np.asarray(den,dtype=float)
    if not len(num) or not len(den) or not np.isfinite(num).all() or not np.isfinite(den).all() or np.all(den==0):raise ValueError("Invalid transfer function coefficients")
    f=np.geomspace(lo,hi,count);w=f*(2*np.pi if unit=="Hz" else 1)
    dv=np.polyval(den,1j*w)
    with np.errstate(divide="ignore",invalid="ignore"):
        h=np.polyval(num,1j*w)/dv
        magnitude=20*np.log10(np.abs(h))
        phase=np.unwrap(np.angle(h))*180/np.pi
    return f,magnitude,phase

def bode_margins(f,mag,phase):
    """Grid-interpolated crossover estimates in the specified range; not a stability proof."""
    def crosses(y,target):
        out=[]
        for i in range(len(y)-1):
            a,b=y[i]-target,y[i+1]-target
            if not np.isfinite(a+b):continue
            if a==0:out.append((i,0.))
            elif a*b<0:out.append((i,-a/(b-a)))
        return out
    interp=lambda a,i,k:float(a[i]+k*(a[i+1]-a[i]))
    frequency=lambda i,k:float(np.exp(interp(np.log(f),i,k)))
    gc=[(frequency(i,k),180+interp(phase,i,k)) for i,k in crosses(mag,0)]
    pc=[]
    finite_phase=phase[np.isfinite(phase)]
    if len(finite_phase):
        for branch in range(int(np.floor((finite_phase.min()+180)/360)),int(np.ceil((finite_phase.max()+180)/360))+1):
            level=-180+360*branch
            pc.extend((frequency(i,k),-interp(mag,i,k)) for i,k in crosses(phase,level))
    return gc,pc

def plot_bode(fig,num,den,lo=.01,hi=100,unit="rad/s",mode="Millimeter"):
    f,mag,phase=bode_values(num,den,lo,hi,unit=unit)
    fig.clear();fig.patch.set_facecolor("#111b2b" if mode=="Dark" else "#ffffff")
    a,b=fig.subplots(2,1,sharex=True)
    for ax in (a,b):style_axes(ax,mode,logx=True)
    l1,=a.plot(f,mag,color="#1769b5",lw=1.7);l2,=b.plot(f,phase,color="#158577",lw=1.7)
    a.set_title("Frequency response");a.set_ylabel("Magnitude (dB)");b.set_ylabel("Phase (°)");b.set_xlabel(f"Frequency ({unit})")
    a.axhline(0,color="#7c8593",ls="--",lw=.8);b.axhline(-180,color="#7c8593",ls="--",lw=.8)
    fig.tight_layout()
    return [(a,l1,f,mag,"Magnitude (dB)"),(b,l2,f,phase,"Phase (°)")],bode_margins(f,mag,phase)

class Cursor:
    """Nearest original data sample; linked vertical frequency markers."""
    def __init__(self,canvas,raw,status=lambda x:None,linked=False):
        self.canvas=canvas;self.raw=raw;self.status=status;self.linked=linked;self.art={};self.previous=None
        self.cid=canvas.mpl_connect("motion_notify_event",self.motion);self.clickid=canvas.mpl_connect("button_press_event",self.click)
        for ax in dict.fromkeys(x[0] for x in raw):
            vert=ax.axvline(0,color="#64748b",ls="--",lw=.8,visible=False)
            hor=ax.axhline(0,color="#64748b",ls="--",lw=.8,visible=False)
            dot,=ax.plot([],[],"o",color="#e77e22",ms=5,visible=False)
            ann=ax.annotate("",(0,0),xytext=(8,12),textcoords="offset points",bbox=dict(boxstyle="round",fc="#172436",ec="#8899ad"),color="white",fontsize=8,visible=False)
            self.art[ax]=(vert,hor,dot,ann)
        self.last=None
    def disconnect(self):
        self.canvas.mpl_disconnect(self.cid);self.canvas.mpl_disconnect(self.clickid)
    def motion(self,event):
        if event.inaxes not in self.art or event.xdata is None:return
        choices=[]
        for ax,line,x,y,label in self.raw:
            if ax!=event.inaxes or not line.get_visible() or len(x)==0:continue
            i=int(np.searchsorted(x,event.xdata));i=min(max(i,0),len(x)-1)
            candidates=range(max(0,i-2),min(len(x),i+3))
            for j in candidates:
                if not np.isfinite(y[j]):continue
                sx,sy=ax.transData.transform((x[j],y[j]))
                choices.append(((sx-event.x)**2+(sy-event.y)**2,ax,x[j],y[j],label))
        if not choices:return
        _,ax,x,y,label=min(choices,key=lambda z:z[0])
        self.last=(x,y,label)
        for a,(v,h,d,an) in self.art.items():
            visible=a==ax or self.linked
            v.set_visible(visible);v.set_xdata([x,x])
            h.set_visible(a==ax);d.set_visible(a==ax);an.set_visible(a==ax)
            if a==ax:
                h.set_ydata([y,y]);d.set_data([x],[y]);an.xy=(x,y);an.set_text(f"{label}\nX={x:.8g}\nY={y:.8g}")
                # Place callout inside axes near right edge.
                an.set_ha("right" if event.x>a.bbox.x0+a.bbox.width*.72 else "left")
                an.set_position((-8,10) if an.get_ha()=="right" else (8,10))
        self.status(f"Sample • {label}  X={x:.9g}  Y={y:.9g}");self.canvas.draw_idle()
    def click(self,event):
        if event.button!=1 or event.inaxes not in self.art or self.last is None:return
        x,y,label=self.last
        if self.previous is None:self.previous=(x,y,label);self.status(f"Cursor A: X={x:.8g}, Y={y:.8g}")
        else:
            a,b,name=self.previous;self.previous=None
            if name!=label:self.status("Choose both cursors on the same signal");return
            dx=x-a;dy=y-b;slope=dy/dx if dx else float("nan")
            self.status(f"ΔX={dx:.8g}  ΔY={dy:.8g}  slope={slope:.8g}")

def print_mm_pdf(path,result,signals):
    """A4 landscape, 1 mm minor grid at 100% physical print scale."""
    W,H=297.,210.;left,bottom,width,height=22.,25.,260.,160.
    fig=Figure(figsize=(W/25.4,H/25.4))
    ax=fig.add_axes([left/W,bottom/H,width/W,height/H]);ax.set_facecolor("#fffaf1")
    x=np.asarray(result.time); ys=[np.asarray(result.signals[k]) for k in signals]
    xmin,xmax=float(x[0]),float(x[-1]);ymin=min(float(y.min()) for y in ys);ymax=max(float(y.max()) for y in ys)
    if ymin==ymax:ymin-=.5;ymax+=.5
    for k,y in zip(signals,ys):ax.plot((x-xmin)*width/(xmax-xmin),(y-ymin)*height/(ymax-ymin),label=k,lw=1.1)
    ax.set_xlim(0,width);ax.set_ylim(0,height)
    for axis in (ax.xaxis,ax.yaxis):axis.set_major_locator(MultipleLocator(10));axis.set_minor_locator(MultipleLocator(1))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v,_:f"{xmin+v/width*(xmax-xmin):.4g}"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v,_:f"{ymin+v/height*(ymax-ymin):.4g}"))
    ax.tick_params(labelsize=6);ax.grid(which="minor",color="#d48c96",lw=.25);ax.grid(which="major",color="#a65662",lw=.6)
    ax.set_xlabel("Time (s)");ax.set_ylabel("Value");ax.legend(loc="best",fontsize=7)
    fig.text(.5,.965,"ENG is easy • A4 engineering chart | 1 mm minor grid • print at actual size (100%)",ha="center",fontsize=9)
    fig.savefig(path,format="pdf")
