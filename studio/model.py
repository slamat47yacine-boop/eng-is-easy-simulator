"""Validated scalar signal-flow models and a restricted expression compiler."""
from __future__ import annotations
import ast
import copy
import json
import math
import tempfile
import os
import re
from pathlib import Path

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
MAX_EXPR = 400_000
MAX_NODES = 80_000
OPS = {ast.Add:"add", ast.Sub:"sub", ast.Mult:"mul", ast.Div:"div", ast.Pow:"pow", ast.Mod:"mod"}
CMP = {ast.Lt:"lt",ast.LtE:"le",ast.Gt:"gt",ast.GtE:"ge",ast.Eq:"eq",ast.NotEq:"ne"}
FUN = {"sin":1,"cos":1,"tan":1,"sqrt":1,"abs":1,"exp":1,"log":1,"log10":1,"tanh":1,
       "asin":1,"acos":1,"atan":1,"floor":1,"ceil":1,"sigmoid":1,"min":2,"max":2,
       "atan2":2,"ifelse":3,"clamp":3}
RESERVED = {"t","pi","e"} | set(FUN)

def finite(v, name):
    if isinstance(v, bool): raise ValueError(f"{name} must be numeric")
    try: v = float(v)
    except (ValueError, TypeError, OverflowError): raise ValueError(f"{name} must be numeric") from None
    if not math.isfinite(v): raise ValueError(f"{name} must be finite")
    return v

def ident(name):
    if not isinstance(name,str) or not IDENT.fullmatch(name) or name.startswith("__"):
        raise ValueError(f"Invalid identifier {name!r}")
    return name

def check_ast(tree,max_nodes,max_depth):
    stack=[(tree,0)]; count=0
    while stack:
        node,depth=stack.pop();count+=1
        if count>max_nodes or depth>max_depth:raise ValueError("Expression exceeds complexity limit")
        stack.extend((child,depth+1) for child in ast.iter_child_nodes(node))

def compile_expr(expr, names):
    if isinstance(expr, str):
        if len(expr)>MAX_EXPR: raise ValueError("Expression too long")
        try: expr=ast.parse(expr, mode="eval").body
        except SyntaxError as e: raise ValueError(f"Invalid expression: {e.msg}") from None
    check_ast(expr,MAX_NODES,160)
    refs=set()
    def visit(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float,bool):
            return ["#"+format(float(n.value),".17g")] if math.isfinite(float(n.value)) else (_ for _ in ()).throw(ValueError("Nonfinite constant"))
        if isinstance(n,ast.Name):
            if n.id in names: refs.add(n.id); return ["v"+str(names.index(n.id))]
            if n.id=="pi": return ["#3.141592653589793"]
            if n.id=="e": return ["#2.718281828459045"]
            raise ValueError(f"Unknown variable {n.id!r}")
        if isinstance(n,ast.BinOp) and type(n.op) in OPS:
            return [OPS[type(n.op)]]+visit(n.left)+visit(n.right)
        if isinstance(n,ast.UnaryOp):
            op={ast.USub:"neg",ast.UAdd:"pos",ast.Not:"not"}.get(type(n.op))
            if op: return [op]+visit(n.operand)
        if isinstance(n,ast.BoolOp) and isinstance(n.op,(ast.And,ast.Or)):
            op="and" if isinstance(n.op,ast.And) else "or"
            result=visit(n.values[-1])
            for item in reversed(n.values[:-1]): result=[op]+visit(item)+result
            return result
        if isinstance(n,ast.Compare) and all(type(o) in CMP for o in n.ops):
            items=[]; left=n.left
            for op,right in zip(n.ops,n.comparators):
                items.append([CMP[type(op)]]+visit(left)+visit(right)); left=right
            result=items[-1]
            for item in reversed(items[:-1]): result=["and"]+item+result
            return result
        if isinstance(n,ast.IfExp): return ["ifelse"]+visit(n.test)+visit(n.body)+visit(n.orelse)
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in FUN and not n.keywords and len(n.args)==FUN[n.func.id]:
            return [n.func.id]+[t for a in n.args for t in visit(a)]
        raise ValueError(f"Unsupported expression element: {type(n).__name__}")
    try: return visit(expr),refs
    except (RecursionError,OverflowError) as e: raise ValueError("Expression too complex") from e

def logic_outputs(outputs, logic):
    """Compile restricted if/elif/else assignments without executing Python."""
    if not logic: return dict(outputs)
    if not isinstance(logic,str) or len(logic)>32000:raise ValueError("Logic must be text of at most 32000 characters")
    try:
        if any(not isinstance(v,str) or len(v)>MAX_EXPR for v in outputs.values()):raise ValueError("Invalid output expression size")
        env={k:ast.parse(v,mode="eval").body for k,v in outputs.items()}
        for node in env.values():check_ast(node,MAX_NODES,160)
        tree=ast.parse(logic,mode="exec");check_ast(tree,2000,30);statements=tree.body
    except SyntaxError as e: raise ValueError(f"Invalid logic: {e.msg}") from None
    allowed=set(outputs)
    def block(statements,start):
        env=dict(start)
        for stmt in statements:
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name) and stmt.targets[0].id in allowed:
                env[stmt.targets[0].id]=stmt.value
            elif isinstance(stmt,ast.If):
                yes,no=block(stmt.body,env),block(stmt.orelse,env)
                env={k:ast.IfExp(test=stmt.test,body=yes[k],orelse=no[k]) if ast.dump(yes[k])!=ast.dump(no[k]) else yes[k] for k in env}
            else: raise ValueError("Logic only supports assignments to declared outputs and if/elif/else")
            for node in env.values():check_ast(node,MAX_NODES,160)
        return env
    return block(statements,env)

def spec(label,category,inputs,outputs,params=None,states=None,derivatives=None,updates=None,sample_time=None,description="",units=None):
    return dict(label=label,category=category,inputs=list(inputs),outputs=dict(outputs),
                parameters=dict(params or {}),states=dict(states or {}),derivatives=dict(derivatives or {}),
                updates=dict(updates or {}),sample_time=sample_time,description=description,units=dict(units or {}))

LIBRARY={
"constant":spec("Constant","Sources",[],{"y":"value"},{"value":1}),
"step":spec("Step","Sources",[],{"y":"high if t >= at else low"},{"low":0,"high":1,"at":0},description="Step changes at at (seconds)."),
"ramp":spec("Ramp","Sources",[],{"y":"offset+slope*max(0,t-at)"},{"offset":0,"slope":1,"at":0}),
"sine":spec("Sine","Sources",[],{"y":"offset+amplitude*sin(2*pi*frequency*t+phase)"},{"offset":0,"amplitude":1,"frequency":1,"phase":0}),
"cosine":spec("Cosine","Sources",[],{"y":"offset+amplitude*cos(2*pi*frequency*t+phase)"},{"offset":0,"amplitude":1,"frequency":1,"phase":0}),
"pulse":spec("Pulse","Sources",[],{"y":"high if (t-at)>=0 and ((t-at)%period)<duty*period else low"},{"low":0,"high":1,"at":0,"period":1,"duty":0.5}),
"clock":spec("Clock","Sources",[],{"y":"t"}),
"gain":spec("Gain","Mathematics",["u"],{"y":"k*u"},{"k":1}),
"sum":spec("Sum","Mathematics",["a","b"],{"y":"a+b"}),
"subtract":spec("Subtract","Mathematics",["a","b"],{"y":"a-b"}),
"product":spec("Product","Mathematics",["a","b"],{"y":"a*b"}),
"divide":spec("Divide","Mathematics",["a","b"],{"y":"a/b"}),
"exponent":spec("Power / exponent","Mathematics",["u"],{"y":"u**exponent"},{"exponent":2}),
"abs":spec("Absolute","Mathematics",["u"],{"y":"abs(u)"}),
"sqrt":spec("Square root","Mathematics",["u"],{"y":"sqrt(u)"}),
"min":spec("Minimum","Mathematics",["a","b"],{"y":"min(a,b)"}),
"max":spec("Maximum","Mathematics",["a","b"],{"y":"max(a,b)"}),
"sin":spec("Sine function","Mathematics",["u"],{"y":"sin(u)"}),
"cos":spec("Cosine function","Mathematics",["u"],{"y":"cos(u)"}),
"exp":spec("Exponential","Mathematics",["u"],{"y":"exp(u)"}),
"log":spec("Natural logarithm","Mathematics",["u"],{"y":"log(u)"}),
"saturation":spec("Saturation","Mathematics",["u"],{"y":"clamp(u,lower,upper)"},{"lower":-1,"upper":1}),
"deadzone":spec("Dead zone","Mathematics",["u"],{"y":"0 if abs(u)<=width else (u-width if u>0 else u+width)"},{"width":0.1}),
"integrator":spec("Integrator","Continuous",["u"],{"y":"x"},states={"x":0},derivatives={"x":"u"}),
"first_order":spec("First-order lag","Continuous",["u"],{"y":"x"},{"gain":1,"tau":1},{"x":0},{"x":"(gain*u-x)/tau"}),
"second_order":spec("Second-order system","Continuous",["u"],{"y":"x"},{"gain":1,"wn":1,"zeta":0.7},{"x":0,"velocity":0},{"x":"velocity","velocity":"wn**2*(gain*u-x)-2*zeta*wn*velocity"}),
"filtered_derivative":spec("Filtered derivative","Continuous",["u"],{"y":"(u-x)/tau"},{"tau":0.01},{"x":0},{"x":"(u-x)/tau"}),
"pi":spec("PI controller","Control",["error"],{"y":"kp*error+ki*integral"},{"kp":1,"ki":1},{"integral":0},{"integral":"error"}),
"pid":spec("PID (filtered D)","Control",["error"],{"y":"kp*error+ki*integral+kd*(error-filtered)/tau"},{"kp":1,"ki":1,"kd":0.05,"tau":0.02},{"integral":0,"filtered":0},{"integral":"error","filtered":"(error-filtered)/tau"},description="Parallel PID; derivative is low-pass filtered. No anti-windup."),
"delay":spec("Unit delay","Discrete",["u"],{"y":"q"},{"Ts":0.1},{"q":0},updates={"q":"u"},sample_time="Ts"),
"discrete_integrator":spec("Discrete integrator","Discrete",["u"],{"y":"q"},{"Ts":0.1},{"q":0},updates={"q":"q+Ts*u"},sample_time="Ts"),
"compare":spec("Greater or equal","Logic",["a","b"],{"y":"a>=b"}),
"and":spec("AND","Logic",["a","b"],{"y":"a!=0 and b!=0"}),
"or":spec("OR","Logic",["a","b"],{"y":"a!=0 or b!=0"}),
"not":spec("NOT","Logic",["u"],{"y":"not u"}),
"xor":spec("XOR","Logic",["a","b"],{"y":"(a!=0)!=(b!=0)"}),
"switch":spec("Conditional switch","Logic",["condition","yes","no"],{"y":"yes if condition else no"}),
"resistor":spec("Resistor (V to I)","Electrical",["voltage"],{"current":"voltage/R","power":"voltage**2/R"},{"R":10},units={"voltage":"V","current":"A","power":"W","R":"Ω"}),
"capacitor":spec("Capacitor (I to V)","Electrical",["current"],{"voltage":"v"},{"C":0.001},{"v":0},{"v":"current/C"},units={"current":"A","voltage":"V","C":"F"}),
"inductor":spec("Inductor (V to I)","Electrical",["voltage"],{"current":"i"},{"L":0.01},{"i":0},{"i":"voltage/L"},units={"voltage":"V","current":"A","L":"H"}),
"rc":spec("RC series circuit","Electrical",["voltage"],{"capacitor_voltage":"v","current":"(voltage-v)/R"},{"R":1000,"C":0.001},{"v":0},{"v":"(voltage-v)/(R*C)"},units={"voltage":"V","capacitor_voltage":"V","current":"A","R":"Ω","C":"F"}),
"rl":spec("RL series circuit","Electrical",["voltage"],{"current":"i","resistor_voltage":"R*i"},{"R":10,"L":0.1},{"i":0},{"i":"(voltage-R*i)/L"},units={"voltage":"V","current":"A","resistor_voltage":"V","L":"H","R":"Ω"}),
"rlc":spec("RLC series circuit","Electrical",["voltage"],{"current":"i","capacitor_voltage":"v"},{"R":10,"L":0.1,"C":0.001},{"i":0,"v":0},{"i":"(voltage-R*i-v)/L","v":"i/C"},units={"voltage":"V","current":"A","capacitor_voltage":"V","R":"Ω","L":"H","C":"F"}),
"dc_motor":spec("DC motor","Machines",["voltage","load_torque"],{"current":"i","speed":"omega","torque":"Kt*i","rpm":"omega*60/(2*pi)"},{"R":2,"L":0.05,"Ke":0.1,"Kt":0.1,"J":0.01,"B":0.001},{"i":0,"omega":0},{"i":"(voltage-R*i-Ke*omega)/L","omega":"(Kt*i-B*omega-load_torque)/J"},description="Linear armature model; no saturation, thermal dynamics or commutation.",units={"voltage":"V","load_torque":"N·m","current":"A","speed":"rad/s","torque":"N·m","rpm":"rpm","R":"Ω","L":"H"}),
"pmsm":spec("PMSM dq (averaged)","Machines",["vd","vq","load_torque"],{"id":"ids","iq":"iqs","omega":"w","torque":"1.5*p*(flux*iqs+(Ld-Lq)*ids*iqs)"},{"Rs":0.4,"Ld":0.005,"Lq":0.005,"flux":0.08,"p":2,"J":0.01,"B":0.001},{"ids":0,"iqs":0,"w":0},{"ids":"(vd-Rs*ids+p*w*Lq*iqs)/Ld","iqs":"(vq-Rs*iqs-p*w*(Ld*ids+flux))/Lq","w":"(1.5*p*(flux*iqs+(Ld-Lq)*ids*iqs)-load_torque-B*w)/J"},description="Rotor dq convention; ideal averaged voltages; unvalidated industrial machine parameters."),
"clarke":spec("Clarke transform","Electrical",["a","b","c"],{"alpha":"(2*a-b-c)/3","beta":"(b-c)/sqrt(3)","zero":"(a+b+c)/3"}),
"park":spec("Park transform","Electrical",["alpha","beta","theta"],{"d":"alpha*cos(theta)+beta*sin(theta)","q":"-alpha*sin(theta)+beta*cos(theta)"}),
"inverse_park":spec("Inverse Park","Electrical",["d","q","theta"],{"alpha":"d*cos(theta)-q*sin(theta)","beta":"d*sin(theta)+q*cos(theta)"}),
"inverse_clarke":spec("Inverse Clarke","Electrical",["alpha","beta","zero"],{"a":"alpha+zero","b":"-alpha/2+sqrt(3)*beta/2+zero","c":"-alpha/2-sqrt(3)*beta/2+zero"}),
"power":spec("Instantaneous power","Electrical",["voltage","current"],{"power":"voltage*current"},units={"voltage":"V","current":"A","power":"W"}),
"three_phase_power":spec("Three-phase instantaneous power","Electrical",["va","vb","vc","ia","ib","ic"],{"p":"va*ia+vb*ib+vc*ic"}),
"buck":spec("Buck converter (averaged CCM)","Power electronics",["vin","duty"],{"current":"i","voltage":"v"},{"L":0.005,"C":0.001,"R":10},{"i":0,"v":0},{"i":"(clamp(duty,0,1)*vin-v)/L","v":"(i-v/R)/C"},description="Ideal averaged CCM; not a switching or discontinuous conduction model."),
"boost":spec("Boost converter (averaged CCM)","Power electronics",["vin","duty"],{"current":"i","voltage":"v"},{"L":0.005,"C":0.001,"R":20},{"i":0,"v":0},{"i":"(vin-(1-clamp(duty,0,0.99))*v)/L","v":"((1-clamp(duty,0,0.99))*i-v/R)/C"},description="Ideal averaged CCM; no switching losses."),
"mass":spec("Mass-spring-damper","Mechanical",["force"],{"position":"x","velocity":"v"},{"mass":1,"damping":0.5,"stiffness":2},{"x":0,"v":0},{"x":"v","v":"(force-damping*v-stiffness*x)/mass"}),
"thermal":spec("Lumped thermal model","Thermal",["heat","ambient"],{"temperature":"temp"},{"Rth":1,"Cth":100},{"temp":25},{"temp":"(heat-(temp-ambient)/Rth)/Cth"}),
"tank":spec("Tank level (linear outflow)","Process",["inflow"],{"level":"h","outflow":"k*max(h,0)"},{"area":1,"k":0.1},{"h":0},{"h":"(inflow-k*max(h,0))/area"}),
"scope":spec("Scope","Sinks",["u"],{"y":"u"}),
"protection":spec("Conditional thermal protection","Automation",["temperature","voltage"],{"enabled":"temperature<limit","alarm":"temperature>=limit","command":"voltage if temperature<limit else 0"},{"limit":85},description="Illustrative simulation only; not safety-certified."),
"ton":spec("TON timer (sampled)","Automation",["enable"],{"done":"elapsed>=preset","elapsed_s":"elapsed"},{"Ts":0.01,"preset":1},{"elapsed":0},updates={"elapsed":"min(preset,elapsed+Ts) if enable else 0"},sample_time="Ts"),
}

# Additional causal electrical/automation models. Machine equations use
# stationary alpha-beta flux states and the amplitude-invariant convention.
D="(Ls*Lr-Lm**2)"
isa=f"((Lr*psa-Lm*pra)/{D})"
isb=f"((Lr*psb-Lm*prb)/{D})"
ira=f"((Ls*pra-Lm*psa)/{D})"
irb=f"((Ls*prb-Lm*psb)/{D})"
torque=f"(1.5*p*(psa*{isb}-psb*{isa}))"
LIBRARY.update({
"three_phase_source":spec("Three-phase voltage source","Sources",[],{"va":"peak*sin(2*pi*frequency*t+phase)","vb":"peak*sin(2*pi*frequency*t+phase-2*pi/3)","vc":"peak*sin(2*pi*frequency*t+phase+2*pi/3)"},{"peak":325.269119,"frequency":50,"phase":0},units={"va":"V","vb":"V","vc":"V"},description="Balanced phase-to-neutral instantaneous voltages; peak is phase amplitude."),
"induction_motor":spec("Induction motor αβ (flux)","Machines",["va","vb","load_torque"],{"ia":isa,"ib":isb,"ira":ira,"irb":irb,"omega":"w","rpm":"w*60/(2*pi)","torque":torque},{"Rs":0.8,"Rr":0.6,"Ls":0.08,"Lr":0.08,"Lm":0.075,"p":2,"J":0.03,"B":0.001},{"psa":0,"psb":0,"pra":0,"prb":0,"w":0},{"psa":f"va-Rs*{isa}","psb":f"vb-Rs*{isb}","pra":f"-Rr*{ira}-p*w*prb","prb":f"-Rr*{irb}+p*w*pra","w":f"({torque}-load_torque-B*w)/J"},units={"va":"V","vb":"V","load_torque":"N·m","ia":"A","ib":"A","ira":"A","irb":"A","omega":"rad/s","rpm":"rpm","torque":"N·m"},description="Linear unsaturated symmetric induction machine, rotor quantities referred to stator, stationary αβ; illustrative parameters, not manufacturer-validated."),
"ideal_transformer":spec("Ideal transformer (causal)","Electrical",["primary_voltage","secondary_current"],{"secondary_voltage":"ratio*primary_voltage","primary_current":"ratio*secondary_current"},{"ratio":0.1},units={"primary_voltage":"V","secondary_voltage":"V","secondary_current":"A","primary_current":"A"},description="Voltage/current mapping with ratio Ns/Np; not an acausal electrical network element."),
"rectifier":spec("Ideal absolute rectifier","Power electronics",["voltage"],{"rectified":"abs(voltage)"},units={"voltage":"V","rectified":"V"},description="Ideal full-wave voltage mapping, omits diode drops and circuit dynamics."),
"averaged_inverter":spec("Average half-bridge","Power electronics",["vdc","duty"],{"voltage":"(clamp(duty,0,1)-0.5)*vdc"},units={"vdc":"V","voltage":"V"},description="Centered ideal averaged half-bridge, duty in [0,1]."),
"pwm":spec("PWM comparator","Power electronics",["duty"],{"gate":"1 if (t%period)<clamp(duty,0,1)*period else 0"},{"period":0.001},description="Causal comparator; switching events with varying duty are not localized. Select sufficiently small step/output interval; not a switching-device simulator."),
"fault_gain":spec("Scheduled gain fault","Diagnostics",["u"],{"y":"u*(fault_gain if at<=t<at+duration else 1)"},{"at":1,"duration":1,"fault_gain":0.5},description="Illustrative signal degradation, not a physical fault model."),
"sensor_bias":spec("Scheduled sensor bias","Diagnostics",["u"],{"y":"u+(bias if at<=t<at+duration else 0)"},{"at":1,"duration":1,"bias":0.1}),
"discrete_pi":spec("Discrete PI","Control",["error"],{"y":"kp*error+ki*integral"},{"kp":1,"ki":1,"Ts":0.01},{"integral":0},updates={"integral":"integral+Ts*error"},sample_time="Ts",description="Integrator sampled; proportional term is continuous feedthrough."),
"tof":spec("TOF timer (sampled)","Automation",["enable"],{"done":"q"},{"Ts":0.01,"preset":1},{"q":0,"elapsed":0},updates={"q":"1 if enable else (elapsed+Ts<preset and q)","elapsed":"0 if enable else min(preset,elapsed+Ts)"},sample_time="Ts",description="Sampled output updates at subsequent sample tick."),
"edge":spec("Rising edge (sampled)","Automation",["u"],{"pulse":"q"},{"Ts":0.01},{"q":0,"previous":0},updates={"q":"u!=0 and previous==0","previous":"u!=0"},sample_time="Ts",description="One-sample delayed pulse convention."),
"counter":spec("Up counter (sampled)","Automation",["enable","reset"],{"count":"q"},{"Ts":0.01},{"q":0},updates={"q":"0 if reset else q+(1 if enable else 0)"},sample_time="Ts",description="Counts enabled scan cycles, not edges."),
})
from .electrical import definitions as electrical_definitions, validate_parameters as validate_electrical_parameters
LIBRARY.update(electrical_definitions(spec))
POSITIVE={"R","L","C","tau","wn","J","Ld","Lq","Rs","Rr","Ls","Lr","mass","Rth","Cth","area","period","Ts","p"}
def validate_spec(raw):
    if not isinstance(raw,dict): raise ValueError("Block definition must be an object")
    s=copy.deepcopy(raw)
    for k,v in {"parameters":{},"states":{},"derivatives":{},"updates":{},"sample_time":None,"units":{},"description":"","category":"Custom","logic":""}.items(): s.setdefault(k,v)
    for k in ("inputs","outputs"):
        if k not in s: raise ValueError(f"Missing {k}")
    if not isinstance(s["inputs"],list) or not all(isinstance(s[k],dict) for k in ("outputs","parameters","states","derivatives","updates","units")):
        raise ValueError("Invalid block structure")
    if not s["outputs"]: raise ValueError("A block must have at least one output")
    names=s["inputs"]+list(s["parameters"])+list(s["states"])
    if len(names)!=len(set(names)) or set(names)&RESERVED: raise ValueError("Repeated or reserved variable name")
    for n in names+list(s["outputs"]): ident(n)
    if len(names)>256 or len(s["outputs"])>64: raise ValueError("Block exceeds port or state limit")
    for k in ("parameters","states"):
        s[k]={n:finite(value,n) for n,value in s[k].items()}
    if set(s["derivatives"]) & set(s["updates"]) or set(s["derivatives"])|set(s["updates"])!=set(s["states"]):
        raise ValueError("Each state needs exactly one derivative or discrete update")
    if s["updates"]:
        if s["sample_time"] not in s["parameters"] or s["parameters"][s["sample_time"]]<=0:
            raise ValueError("Discrete blocks need a positive sample_time parameter")
    if not all(isinstance(v,str) for k in ("outputs","derivatives","updates") for v in s[k].values()):
        raise ValueError("Equations must be strings")
    cn=["t"]+names
    for e in list(logic_outputs(s["outputs"],s["logic"]).values())+list(s["derivatives"].values())+list(s["updates"].values()):
        compile_expr(e,cn)
    s["label"]=str(s.get("label","Custom block"))[:80]
    s["category"]=str(s["category"])[:80]
    return s

def model_new(name="Untitled"):
    return {"schema":1,"name":name,"blocks":[],"links":[],"custom":{},"config":{"start":0.0,"stop":5.0,"step":0.01,"sample":0.01,"solver":"rk4","min_step":1e-8,"max_step":0.1,"rtol":1e-6,"atol":1e-9,"error_margin_pct":2.0,"error_margin_abs":0.0,"max_steps":1000000}}

def get_spec(model,typ):
    if typ in LIBRARY: return LIBRARY[typ]
    if typ in model.get("custom",{}): return validate_spec(model["custom"][typ])
    raise ValueError(f"Unknown block type: {typ}")

def add_block(model,typ,x=100,y=100,block_id=None):
    s=get_spec(model,typ)
    if block_id is None:
        i=1
        while any(b["id"]==typ+str(i) for b in model["blocks"]): i+=1
        block_id=typ+str(i)
    ident(block_id)
    if any(b["id"]==block_id for b in model["blocks"]): raise ValueError("Duplicate block ID")
    b={"id":block_id,"type":typ,"name":s["label"],"x":x,"y":y,"params":copy.deepcopy(s["parameters"]),"initial":copy.deepcopy(s["states"])}
    model["blocks"].append(b); return b

def connect(model,source,out,target,inp):
    blocks={b["id"]:b for b in model["blocks"]}
    if source not in blocks or target not in blocks: raise ValueError("Unknown block")
    src,dst=get_spec(model,blocks[source]["type"]),get_spec(model,blocks[target]["type"])
    if out not in src["outputs"] or inp not in dst["inputs"]: raise ValueError("Invalid port")
    model["links"]=[l for l in model["links"] if (l["target"],l["in"])!=(target,inp)]
    model["links"].append({"source":source,"out":out,"target":target,"in":inp})

def load_model(path):
    p=Path(path)
    if p.stat().st_size>20_000_000: raise ValueError("Model file exceeds size limit")
    m=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(m,dict) or m.get("schema")!=1 or not isinstance(m.get("blocks"),list) or not isinstance(m.get("links"),list):
        raise ValueError("Not a supported Engineering Studio model")
    if len(m["blocks"])>2000 or len(m["links"])>100000 or not isinstance(m.get("custom",{}),dict):
        raise ValueError("Model exceeds structure limits")
    ids=[]
    for k,definition in m.get("custom",{}).items():
        ident(k)
        if k in LIBRARY:raise ValueError("Custom block cannot replace a built-in")
        validate_spec(definition)
    for b in m["blocks"]:
        ids.append(ident(b["id"])); get_spec(m,b["type"])
        for coordinate in ("x","y"):
            b[coordinate]=finite(b.get(coordinate,100),coordinate)
            if not 0<=b[coordinate]<=1000000:raise ValueError("Block position out of range")
        if not isinstance(b.get("name",""),str):raise ValueError("Invalid block label")
    if len(set(ids))!=len(ids):raise ValueError("Duplicate block ID")
    for l in m["links"]:
        if not isinstance(l,dict) or not all(isinstance(l.get(k),str) for k in ("source","target","out","in")):raise ValueError("Invalid link structure")
    return m

def save_model(model,path):
    p=Path(path); p.parent.mkdir(parents=True,exist_ok=True)
    data=json.dumps(model,indent=2,allow_nan=False)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=p.parent,prefix=".studio-model-",suffix=".tmp",delete=False) as f:
            tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def compile_model(m):
    if m.get("schema")!=1: raise ValueError("Unsupported model schema")
    cfg={**model_new()["config"],**m.get("config",{})}
    for k in ("start","stop","step","sample","min_step","max_step","rtol","atol","error_margin_pct","error_margin_abs","max_steps"): cfg[k]=finite(cfg[k],k)
    if not cfg["start"]<cfg["stop"] or min(cfg[k] for k in ("step","sample","min_step","max_step","rtol","atol"))<=0 or cfg["min_step"]>cfg["max_step"] or min(cfg["error_margin_pct"],cfg["error_margin_abs"])<0:
        raise ValueError("Invalid time range, step size, tolerance or error margin")
    if cfg["solver"] not in ("euler","rk4","rk45"): raise ValueError("Supported solvers: Euler, RK4, adaptive RK45")
    if cfg["max_steps"]!=int(cfg["max_steps"]) or not 1<=cfg["max_steps"]<=10_000_000: raise ValueError("max_steps must be an integer in [1, 10000000]")
    if (cfg["stop"]-cfg["start"])/cfg["sample"]>200000: raise ValueError("Too many output samples (limit 200000)")
    blocks=m["blocks"]
    if not 1<=len(blocks)<=2000: raise ValueError("Model must contain 1–2000 blocks")
    ids=[ident(b["id"]) for b in blocks]
    if len(set(ids))!=len(ids): raise ValueError("Duplicate IDs")
    specs=[get_spec(m,b["type"]) for b in blocks]
    idx={b:i for i,b in enumerate(ids)}
    incoming={}
    for l in m["links"]:
        a,b=idx.get(l["source"]),idx.get(l["target"])
        if a is None or b is None or l["out"] not in specs[a]["outputs"] or l["in"] not in specs[b]["inputs"]: raise ValueError("Invalid link")
        u1,u2=specs[a].get("units",{}).get(l["out"]),specs[b].get("units",{}).get(l["in"])
        if u1 and u2 and u1!=u2: raise ValueError(f"Incompatible explicit port units: {ids[a]}.{l['out']} ({u1}) → {ids[b]}.{l['in']} ({u2}); insert an explicit conversion")
        key=(b,l["in"])
        if key in incoming: raise ValueError("Input connected multiple times")
        incoming[key]=(a,list(specs[a]["outputs"]).index(l["out"]))
    lines=[]; direct=[]; inputs=[]; headers=["time"]; events=[]
    for i,(b,s) in enumerate(zip(blocks,specs)):
        params={**s["parameters"],**b.get("params",{})}; initial={**s["states"],**b.get("initial",{})}
        if set(params)!=set(s["parameters"]) or set(initial)!=set(s["states"]): raise ValueError(f"{b['id']}: unknown parameter or state")
        params={k:finite(v,f"{b['id']}.{k}") for k,v in params.items()}
        initial={k:finite(v,f"{b['id']}.{k}") for k,v in initial.items()}
        if b["type"] in LIBRARY:
            for k,p in params.items():
                if k in POSITIVE and p<=0: raise ValueError(f"{b['id']}.{k} must be positive")
            try:validate_electrical_parameters(b["type"],params,initial)
            except ValueError as e:raise ValueError(f"{b['id']}: {e}") from None
            if b["type"]=="induction_motor" and (params["Lm"]<0 or params["Ls"]*params["Lr"]<=params["Lm"]**2):raise ValueError("Inductance matrix must be positive definite: Ls*Lr > Lm²")
            if b["type"] in ("fault_gain","sensor_bias") and params["duration"]<0:raise ValueError("Fault duration cannot be negative")
            if "duty" in params and not 0<=params["duty"]<=1: raise ValueError("Pulse duty must be 0–1")
            if "lower" in params and params["lower"]>params["upper"]: raise ValueError("lower must not exceed upper")
        names=["t"]+s["inputs"]+list(s["parameters"])+list(s["states"])
        out=[]; deps=set()
        for ex in logic_outputs(s["outputs"],s.get("logic","")).values():
            tok,ref=compile_expr(ex,names); out.append(tok); deps|=ref
        deriv=[]; upd=[]
        for st in s["states"]:
            deriv.append(compile_expr(s["derivatives"].get(st,"0"),names)[0])
            upd.append(compile_expr(s["updates"].get(st,st),names)[0])
        is_direct=bool(deps&set(s["inputs"])); direct.append(is_direct)
        pairs=[]
        for inp in s["inputs"]:
            if (i,inp) not in incoming: raise ValueError(f"{b['id']}.{inp}: required input is not connected")
            pairs.append(incoming[(i,inp)])
        inputs.append(pairs)
        sample=params[s["sample_time"]] if s.get("updates") else 0
        if sample and ((cfg["stop"]-cfg["start"])/sample>cfg["max_steps"]): raise ValueError(f"{b['id']}: too many discrete sample events")
        if s.get("updates") and sample<=0: raise ValueError("Discrete block sample time must be positive")
        if b["type"]=="step": events.append(params["at"])
        if b["type"] in ("fault_gain","sensor_bias","phase_fault"): events.extend([params["at"],params["at"]+params["duration"]])
        if b["type"]=="pulse":
            start,per,duty=params["at"],params["period"],params["duty"]
            n0=max(0,math.floor((cfg["start"]-start)/per))
            n1=max(0,math.ceil((cfg["stop"]-start)/per))
            if n1-n0>200000: raise ValueError("Too many pulse events")
            for n in range(n0,n1+1): events.extend([start+n*per,start+(n+duty)*per])
        lines.append(f"{b['id']} {len(pairs)} {len(params)} {len(initial)} {len(out)} {int(is_direct)} {sample:.17g}")
        lines.append(" ".join(f"{params[k]:.17g}" for k in s["parameters"]))
        lines.append(" ".join(f"{initial[k]:.17g}" for k in s["states"]))
        lines.append(" ".join(f"{int(k in s['updates'])}" for k in s["states"]))
        lines.append(" ".join(f"{a} {p}" for a,p in pairs))
        for tokens in out+deriv+upd: lines.append(str(len(tokens))+" "+" ".join(tokens))
        headers.extend(f"{b['id']}.{p}" for p in s["outputs"])
    # Remove state-only output dependencies, not dependencies of derivatives.
    from graphlib import TopologicalSorter,CycleError
    try: order=list(TopologicalSorter({i:{a for a,_ in inputs[i]} if direct[i] else set() for i in range(len(blocks))}).static_order())
    except CycleError as e: raise ValueError("Unsupported direct-feedthrough algebraic loop: "+" → ".join(ids[i] for i in e.args[1])) from None
    events=sorted({v for v in events if cfg["start"]<v<=cfg["stop"]})
    nrows=math.ceil((cfg["stop"]-cfg["start"])/cfg["sample"])+1
    if nrows*len(headers)>10_000_000: raise ValueError("Result exceeds 10 million values; increase output sample interval")
    header="EAIS1\n"+" ".join(str(cfg[k]) for k in ("solver","start","stop","step","sample","min_step","max_step","rtol","atol"))+f" {int(cfg['max_steps'])}\n"
    header+=f"{len(blocks)} {len(events)}\n"+" ".join(format(v,".17g") for v in events)+"\n"+" ".join(map(str,order))+"\n"
    return header+"\n".join(lines)+"\n", headers, cfg
