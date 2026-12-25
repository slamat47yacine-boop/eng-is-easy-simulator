"""Schematic pictograms drawn on the causal block canvas, not electrical terminals."""
import math
MAP={
"resistor":"resistor","capacitor":"capacitor","inductor":"coil","rc":"rc","rl":"coil","rlc":"rlc",
"dc_motor":"motor","pmsm":"motor","induction_motor":"motor","three_phase_source":"ac","sine":"ac","cosine":"ac",
"ideal_transformer":"transformer","transformer_isolated_3ph":"transformer","isolated_forward":"transformer",
"isolation_barrier":"barrier","isolated_gate":"barrier","diode_drop":"diode","rectifier":"bridge","bridge_rectifier_3ph":"bridge",
"averaged_inverter":"switch","inverter_3ph_average":"bridge","buck":"converter","boost":"converter",
"dc_link":"capacitor","dc_link_precharge":"rc","complementary_pwm":"pwm","pwm":"pwm","switch_losses":"switch",
"lc_output_filter":"rlc","cable_drop":"resistor","rms_voltage":"voltmeter","rms_current":"ammeter","power":"meter","three_phase_power":"meter",
"overcurrent_trip":"breaker","voltage_window_trip":"breaker","motor_overload":"breaker","contactor_3ph":"breaker","residual_current":"meter",
"phase_loss_trip":"breaker","gate_interlock":"breaker","protection":"breaker","phase_fault":"fault","neural_network":"nn","random_forest_demo":"forest","scope":"scope"}
def icon_for(typ,s):
    if typ in MAP:return MAP[typ]
    if s.get("category")=="ML":return "forest" if s.get("ml",{}).get("kind")=="forest" else "nn"
    return None

def draw_icon(canvas,kind,cx,cy,scale,color,tag):
    if not kind:return
    a=max(.3,scale); lw=max(1,1.6*a)
    def xy(x,y):return cx+x*a,cy+y*a
    def line(*pts,**kwargs):
        canvas.create_line(*[v for p in pts for v in xy(*p)],fill=color,width=lw,tags=(tag,),**kwargs)
    def rect(x,y,u,v):canvas.create_rectangle(*xy(x,y),*xy(u,v),outline=color,width=lw,tags=(tag,))
    def oval(x,y,r):canvas.create_oval(*xy(x-r,y-r),*xy(x+r,y+r),outline=color,width=lw,tags=(tag,))
    def text(x,y,t):canvas.create_text(*xy(x,y),text=t,fill=color,font=("Arial",max(6,int(10*a)),"bold"),tags=(tag,))
    def coil(x,y,n=4,spacing=8):
        # Sample each semicircle as a smooth polyline to remain independent of Tk arc orientation.
        points=[]
        for k in range(n):
            for j in range(9):
                theta=math.pi*(1-j/8)
                points.append((x+k*spacing+(spacing/2)*(1+math.cos(theta)),y-5*math.sin(theta)))
        line(*points)
    def resistor(x=0,y=0):
        line((x-24,y),(x-15,y));rect(x-15,y-6,x+15,y+6);line((x+15,y),(x+24,y))
    def cap(x=0,y=0):
        line((x-20,y),(x-4,y));line((x-4,y-10),(x-4,y+10));line((x+4,y-10),(x+4,y+10));line((x+4,y),(x+20,y))
    def diode(x=0,y=0):
        line((x-22,y),(x-11,y));line((x-11,y-10),(x+8,y),(x-11,y+10),(x-11,y-10));line((x+8,y-10),(x+8,y+10));line((x+8,y),(x+22,y))
    if kind=="resistor":resistor()
    elif kind=="capacitor":cap()
    elif kind=="coil":line((-25,0),(-16,0));coil(-16,0);line((16,0),(25,0))
    elif kind=="rc":
        resistor(-25,0);cap(24,0)
    elif kind=="rlc":
        resistor(-39,0);coil(-16,0);cap(37,0)
    elif kind=="motor":
        line((-30,0),(-15,0));oval(0,0,15);text(0,0,"M");line((15,0),(30,0))
    elif kind=="ac":
        oval(0,0,15);line((-30,0),(-15,0));line((15,0),(30,0))
        line(*[(x,5*math.sin(x*math.pi/10)) for x in range(-10,11)])
    elif kind=="transformer":
        for sign in (-1,1):
            points=[]
            for k in range(3):
                for j in range(9):
                    theta=math.pi*(1-j/8)
                    points.append((sign*(8+5*math.sin(theta)),-12+k*8+4*(1+math.cos(theta))))
            line(*points)
            line((sign*24,-12),(sign*8,-12));line((sign*24,12),(sign*8,12))
        line((-3,-16),(-3,16));line((3,-16),(3,16))
    elif kind=="barrier":
        rect(-30,-12,-9,12);rect(9,-12,30,12);line((-3,-16),(-3,16),dash=(3,3));line((3,-16),(3,16),dash=(3,3))
        text(-19,0,"IN");text(19,0,"OUT")
    elif kind=="diode":diode()
    elif kind=="bridge":
        line((0,-16),(25,0),(0,16),(-25,0),(0,-16));text(0,0,"~⎓")
    elif kind=="converter":rect(-27,-12,27,12);line((-27,12),(27,-12));text(-12,-3,"DC");text(12,4,"DC")
    elif kind=="pwm":line((-30,10),(-25,10),(-25,-10),(-8,-10),(-8,10),(5,10),(5,-10),(22,-10),(22,10),(30,10))
    elif kind=="switch":
        line((-20,-14),(0,-14),(0,-8));line((0,-6),(0,6));line((0,8),(0,14),(20,14));line((-7,-9),(-7,9));line((-24,0),(-7,0))
    elif kind=="breaker":
        line((-30,0),(-14,0));oval(-12,0,2);oval(12,0,2);line((-10,-1),(9,-11));line((14,0),(30,0))
    elif kind in ("meter","voltmeter","ammeter"):
        oval(0,0,14);text(0,0,{"meter":"W","voltmeter":"V","ammeter":"A"}[kind])
    elif kind=="fault":line((-4,-16),(-13,2),(0,2),(-5,16),(15,-5),(2,-5),(8,-16))
    elif kind=="nn":
        layers=[[(-29,-8),(-29,8)],[(0,-12),(0,0),(0,12)],[(29,0)]]
        for left,right in zip(layers,layers[1:]):
            for p in left:
                for q in right:line(p,q)
        for layer in layers:
            for x,y in layer:canvas.create_oval(*xy(x-3,y-3),*xy(x+3,y+3),fill="#172536",outline=color,width=lw,tags=(tag,))
    elif kind=="forest":
        for x in (-20,0,20):
            line((x,-12),(x-7,0),(x-7,8));line((x,-12),(x+7,0),(x+7,8))
            oval(x,-12,2)
    elif kind=="scope":
        rect(-25,-13,25,13);line((-19,4),(-10,4),(-10,-7),(0,-7),(0,7),(14,7),(14,-3),(19,-3))
