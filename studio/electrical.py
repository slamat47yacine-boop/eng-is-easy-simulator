"""Causal engineering models. Not a physical-wire/DAE or certified protection solver."""
def definitions(spec):
    P="Power electronics"; I="Isolation & interfaces"; F="Protection & faults"; E="Electrical"; M="ML"
    d={}
    def add(key,label,category,inputs,outputs,params=None,states=None,derivatives=None,updates=None,sample_time=None,description="",units=None):
        d[key]=spec(label,category,inputs,outputs,params,states,derivatives,updates,sample_time,description,units)
    add("transformer_isolated_3ph","3-phase isolation transformer (ideal)",I,
        ["va","vb","vc"],{"sa":"ratio*va","sb":"ratio*vb","sc":"ratio*vc"},
        {"ratio":1,"rated_primary_peak":400,"rated_secondary_peak":400},
        description="Ideal balanced per-phase voltage mapping. Ratio Ns/Np; voltage ratings are review metadata, not a withstand, core, fault-current or winding-network calculation.",
        units={"va":"V","vb":"V","vc":"V","sa":"V","sb":"V","sc":"V","rated_primary_peak":"V","rated_secondary_peak":"V"})
    d["transformer_isolated_3ph"]["outputs"]["overrating"]="max(abs(va),max(abs(vb),abs(vc)))>rated_primary_peak or ratio*max(abs(va),max(abs(vb),abs(vc)))>rated_secondary_peak"
    add("isolation_barrier","Barrier leakage / stress monitor",I,["vcm","dvcm_dt"],
        {"leakage":"vcm/Riso+Ciso*dvcm_dt","peak_stress_ratio":"abs(vcm)/rated_peak","alarm":"abs(vcm)>rated_peak or abs(vcm/Riso+Ciso*dvcm_dt)>leak_limit"},
        {"Riso":1e8,"Ciso":1e-10,"rated_peak":1000,"leak_limit":0.001},
        description="Parallel insulation R and parasitic C; imposed voltage and derivative. No dielectric breakdown, creepage or compliance assessment.",
        units={"vcm":"V","dvcm_dt":"V/s","Riso":"Ω","Ciso":"F","rated_peak":"V","leak_limit":"A","leakage":"A"})
    add("isolated_gate","Isolated gate command (sampled)",I,["command","enable","dvcm_dt"],
        {"gate":"q","cmti_alarm":"alarm"},{"Ts":1e-6,"cmti_limit":5e10},{"q":0,"alarm":0},
        updates={"q":"command!=0 and enable!=0 and abs(dvcm_dt)<=cmti_limit","alarm":"abs(dvcm_dt)>cmti_limit"},sample_time="Ts",
        description="One-sample delay, disable above user-defined CMTI threshold; idealized signal isolation only, no device certification.",
        units={"dvcm_dt":"V/s","cmti_limit":"V/s","Ts":"s"})
    add("isolated_forward","Isolated forward DC-DC (averaged)",P,["vin","duty","load_current"],
        {"voltage":"v","inductor_current":"i","input_current":"ratio*clamp(duty,0,dmax)*i","current_alarm":"abs(i)>rated_current"},
        {"ratio":0.25,"L":0.001,"C":0.002,"Rseries":0.05,"dmax":0.45,"rated_current":10},
        {"i":0,"v":0},{"i":"(ratio*clamp(duty,0,dmax)*vin-v-Rseries*i)/L","v":"(i-load_current)/C"},
        description="Averaged continuous-current forward stage, valid only in assumed CCM; transformer reset, diode commutation, reverse current and insulation coordination not modeled.",
        units={"vin":"V","voltage":"V","load_current":"A","inductor_current":"A","input_current":"A","L":"H","C":"F","Rseries":"Ω","rated_current":"A"})
    add("bridge_rectifier_3ph","3-phase diode bridge (voltage map)",P,["va","vb","vc"],
        {"vdc":"max(0,max(va,max(vb,vc))-min(va,min(vb,vc))-2*Vf)"},{"Vf":0.9},
        description="Unloaded voltage mapping with two assumed forward drops; no commutation, DC-link dynamics or current network.",
        units={"va":"V","vb":"V","vc":"V","vdc":"V","Vf":"V"})
    add("dc_link","DC link capacitor + ESR",P,["source_current","load_current"],
        {"vdc":"v+ESR*(source_current-load_current)","stored_energy":"0.5*C*v**2","loss":"ESR*(source_current-load_current)**2","overvoltage":"abs(v+ESR*(source_current-load_current))>rated_voltage"},
        {"C":0.0047,"ESR":0.02,"rated_voltage":700},{"v":0},{"v":"(source_current-load_current)/C"},
        description="Causal capacitor state plus ESR using imposed net current. Negative voltage is mathematical, not a validated capacitor operating mode.",
        units={"source_current":"A","load_current":"A","vdc":"V","stored_energy":"J","loss":"W","C":"F","ESR":"Ω","rated_voltage":"V"})
    add("dc_link_precharge","DC link RC precharge (explicit path)",P,["vin","enable","load_current"],
        {"voltage":"v","precharge_current":"(vin-v)/Rcharge if enable else 0","ready":"abs(v-vin)<=ready_fraction*max(abs(vin),1) and enable!=0","resistor_loss":"(vin-v)**2/Rcharge if enable else 0"},
        {"Rcharge":20,"C":0.0047,"ready_fraction":0.05},{"v":0},{"v":"(((vin-v)/Rcharge if enable else 0)-load_current)/C"},
        description="RC charging and load-current model; no bypass-contactor or discharge topology. Ready is a simulation criterion only.",
        units={"vin":"V","load_current":"A","voltage":"V","precharge_current":"A","resistor_loss":"W","Rcharge":"Ω","C":"F"})
    add("inverter_3ph_average","3-phase two-level inverter (average)",P,["vdc","da","db","dc","enable"],
        {p:f"(clamp({q},0,1)-(clamp(da,0,1)+clamp(db,0,1)+clamp(dc,0,1))/3)*vdc if enable else 0" for p,q in (("va","da"),("vb","db"),("vc","dc"))},
        description="Phase-to-floating-neutral average voltages. Disabled output is a zero-voltage abstraction, not an open power stage or regeneration model.",
        units={"vdc":"V","va":"V","vb":"V","vc":"V"})
    add("complementary_pwm","Complementary PWM + dead interval",P,["duty","enable"],
        {"gate_hi":"high","gate_lo":"low","both_on":"high and low","blank_remaining":"blank_left"},
        {"period":0.001,"dead_time":1e-5,"Ts":1e-6},{"high":0,"low":0,"blank_left":0},
        updates={"high":"enable!=0 and (t%period)<clamp(duty,0,1)*period and low==0 and blank_left<=0",
                 "low":"enable!=0 and (t%period)>=clamp(duty,0,1)*period and high==0 and blank_left<=0",
                 "blank_left":"dead_time if not enable or (high!=0 and (t%period)>=clamp(duty,0,1)*period) or (low!=0 and (t%period)<clamp(duty,0,1)*period) else max(0,blank_left-Ts)"},sample_time="Ts",
        description="Sampled complementary commands; state-based blank interval after each opposite transition, including changing duty. One tick latency; not physical gate-driver certification.",
        units={"period":"s","dead_time":"s","Ts":"s","blank_remaining":"s"})
    add("gate_interlock","Gate interlock & shoot-through flag",F,["high_request","low_request","enable"],
        {"gate_hi":"high_request!=0 and low_request==0 and enable!=0","gate_lo":"low_request!=0 and high_request==0 and enable!=0","conflict":"high_request!=0 and low_request!=0"},
        description="Blocks simultaneous gate commands. No propagation delay, dead-time or hardware fault certification.")
    # Conduction and event-averaged switching losses using externally imposed current.
    add("switch_losses","MOSFET / IGBT loss & junction proxy",P,["current","vbus","duty","ambient"],
        {"conduction_loss":"clamp(duty,0,1)*(Vdrop*abs(current)+Ron*current**2)",
         "switching_loss":"fsw*(Eon+Eoff)*abs(vbus)/Vref*abs(current)/Iref if 0<duty<1 else 0",
         "junction_temperature":"tj","thermal_alarm":"tj>Tmax"},
        {"Ron":0.025,"Vdrop":0,"fsw":10000,"Eon":0.0002,"Eoff":0.0002,"Vref":400,"Iref":10,"Rth":2,"Cth":10,"Tmax":125},
        {"tj":25},{"tj":"(clamp(duty,0,1)*(Vdrop*abs(current)+Ron*current**2)+(fsw*(Eon+Eoff)*abs(vbus)/Vref*abs(current)/Iref if 0<duty<1 else 0)-(tj-ambient)/Rth)/Cth"},
        description="Simplified linear loss scaling at specified reference voltage/current, lumped thermal network; use independent device data, no validated SOA model.",
        units={"current":"A","vbus":"V","ambient":"°C","junction_temperature":"°C","conduction_loss":"W","switching_loss":"W","Ron":"Ω","Vdrop":"V","fsw":"Hz","Eon":"J","Eoff":"J","Vref":"V","Iref":"A","Rth":"K/W","Cth":"J/K","Tmax":"°C"})
    add("diode_drop","Diode forward-loss proxy",P,["current"],{"forward_drop":"Vf+Rd*current if current>0 else 0","loss":"(Vf+Rd*current)*current if current>0 else 0","reverse_request":"current<0"},
        {"Vf":0.8,"Rd":0.01},description="Forward conduction loss for imposed current; reverse request flag, not a physical diode I/V network or reverse recovery model.",
        units={"current":"A","forward_drop":"V","loss":"W","Vf":"V","Rd":"Ω"})
    add("lc_output_filter","LC filter with series loss",P,["voltage","load_current"],
        {"filtered_voltage":"v","inductor_current":"i","loss":"Rseries*i**2"},{"L":0.001,"C":0.001,"Rseries":0.2},
        {"i":0,"v":0},{"i":"(voltage-v-Rseries*i)/L","v":"(i-load_current)/C"},
        description="Single phase or DC causal filter, imposed output load current; no common-mode cable or dv/dt certification.",
        units={"voltage":"V","load_current":"A","filtered_voltage":"V","inductor_current":"A","loss":"W","L":"H","C":"F","Rseries":"Ω"})
    add("cable_drop","Cable series voltage-drop proxy",E,["vin","current","di_dt"],
        {"vout":"vin-Rline*current-Lline*di_dt","loss":"Rline*current**2","overcurrent":"abs(current)>rated_current"},
        {"Rline":0.2,"Lline":0.0002,"rated_current":20},description="Lumped causal cable; no distributed reflections, insulation or actual ampacity assessment.",
        units={"vin":"V","vout":"V","current":"A","di_dt":"A/s","loss":"W","Rline":"Ω","Lline":"H","rated_current":"A"})
    add("rms_voltage","Voltage RMS (exponential window)",E,["voltage"],{"rms":"sqrt(max(0,m2))"},{"tau":0.1},{"m2":0},{"m2":"(voltage**2-m2)/tau"},
        description="Exponential mean-square; not an exact one-cycle RMS window.",units={"voltage":"V","rms":"V","tau":"s"})
    add("rms_current","Current RMS (exponential window)",E,["current"],{"rms":"sqrt(max(0,m2))"},{"tau":0.1},{"m2":0},{"m2":"(current**2-m2)/tau"},
        description="Exponential mean-square; not a standardized protective relay measurement.",units={"current":"A","rms":"A","tau":"s"})
    add("voltage_window_trip","DC bus voltage window trip",F,["voltage","reset"],{"trip":"q","permit":"not q"},{"vmin":100,"vmax":700,"Ts":0.001},{"q":0},
        updates={"q":"1 if voltage<vmin or voltage>vmax else (0 if reset else q)"},sample_time="Ts",
        description="Sampled latched trip; fault has priority over reset. User-defined thresholds, not actual relay settings.",
        units={"voltage":"V","vmin":"V","vmax":"V","Ts":"s"})
    add("overcurrent_trip","Overcurrent trip + delay (latched)",F,["current","reset"],{"trip":"latched","permit":"not latched","elapsed":"elapsed_s"},
        {"limit":10,"delay_s":0.02,"Ts":0.001},{"elapsed_s":0,"latched":0},
        updates={"elapsed_s":"min(delay_s,elapsed_s+Ts) if abs(current)>limit else 0",
                 "latched":"1 if abs(current)>limit and elapsed_s+Ts>=delay_s else (0 if reset and abs(current)<=limit else latched)"},sample_time="Ts",
        description="Definite-time sampled latch. Reset only when current is within limit. Times are illustrative, not protection coordination.",
        units={"current":"A","limit":"A","delay_s":"s","elapsed":"s","Ts":"s"})
    add("residual_current","Residual current monitor",F,["ia","ib","ic","ineutral"],{"residual":"ia+ib+ic+ineutral","alarm":"abs(ia+ib+ic+ineutral)>limit"},
        {"limit":0.03},description="Signed instantaneous current sum; assumes consistent direction convention. Not a standardized RCD or trip model.",
        units={"ia":"A","ib":"A","ic":"A","ineutral":"A","residual":"A","limit":"A"})
    add("motor_overload","3-phase motor I² thermal proxy",F,["ia","ib","ic","reset"],
        {"thermal_index":"theta","trip":"q","permit":"not q"},{"rated_current":10,"thermal_tau":20,"trip_index":1.2,"reset_index":0.8,"Ts":0.01},
        {"theta":0,"q":0},{"theta":"((ia**2+ib**2+ic**2)/(3*rated_current**2)-theta)/thermal_tau"},
        updates={"q":"1 if theta>=trip_index else (0 if reset and theta<=reset_index else q)"},sample_time="Ts",
        description="First-order mean-square heating proxy, sampled latched overload output. Not a real thermal relay trip class or winding temperature estimator.",
        units={"ia":"A","ib":"A","ic":"A","rated_current":"A","thermal_tau":"s","Ts":"s"})
    v2max="max(a2,max(b2,c2))"
    v2min="min(a2,min(b2,c2))"
    unhealthy=f"({v2max}<min_rms**2 or {v2min}<min_ratio**2*{v2max})"
    add("phase_loss_trip","Phase loss / voltage imbalance trip",F,["va","vb","vc","reset"],
        {"trip":"q","permit":"not q","rms_a":"sqrt(max(0,a2))","rms_b":"sqrt(max(0,b2))","rms_c":"sqrt(max(0,c2))"},
        {"tau":0.04,"warmup":0.15,"min_ratio":0.6,"min_rms":10,"Ts":0.002},
        {"a2":0,"b2":0,"c2":0,"q":0},{"a2":"(va**2-a2)/tau","b2":"(vb**2-b2)/tau","c2":"(vc**2-c2)/tau"},
        updates={"q":f"1 if t>=warmup and {unhealthy} else (0 if reset and t>=warmup and not {unhealthy} else q)"},sample_time="Ts",
        description="Exponential RMS proxy; after warmup, latches on loss/imbalance per illustrative thresholds. Not a standards-based phase relay.",
        units={"va":"V","vb":"V","vc":"V","min_rms":"V","rms_a":"V","rms_b":"V","rms_c":"V","tau":"s","warmup":"s","Ts":"s"})
    add("contactor_3ph","3-phase enable contactor (signal model)",F,["va","vb","vc","permit","command"],
        {"sa":"va if permit and command else 0","sb":"vb if permit and command else 0","sc":"vc if permit and command else 0","closed":"permit!=0 and command!=0"},
        description="Zeroes modeled phase voltage when open. Does not emulate open terminals, arcs, stored-energy discharge or isolation verification.",
        units={"va":"V","vb":"V","vc":"V","sa":"V","sb":"V","sc":"V"})
    add("phase_fault","Scheduled phase sag / loss",F,["va","vb","vc"],{"sa":"va*(factor_a if at<=t<at+duration else 1)","sb":"vb*(factor_b if at<=t<at+duration else 1)","sc":"vc*(factor_c if at<=t<at+duration else 1)","active":"at<=t<at+duration"},
        {"at":1,"duration":0.25,"factor_a":0,"factor_b":1,"factor_c":1},description="Controlled per-phase voltage scaling; not a fault-current or arc model.",
        units={"va":"V","vb":"V","vc":"V","sa":"V","sb":"V","sc":"V","at":"s","duration":"s"})
    # Directly placeable NN with adjustable numeric weights; no training implicit.
    weights={"w11":1,"w12":0,"b1":0,"w21":0,"w22":1,"b2":0,"w31":0.5,"w32":0.5,"b3":0,"v1":1,"v2":1,"v3":0,"bias":0}
    add("neural_network","Neural network • editable 2→3→1",M,["x1","x2"],
        {"prediction":"bias+v1*tanh(w11*x1+w12*x2+b1)+v2*tanh(w21*x1+w22*x2+b2)+v3*tanh(w31*x1+w32*x2+b3)"},weights,
        description="Untrained demonstration network: 2 input, 3 tanh hidden neurons, linear output. Edit weights or train a model in ML Studio; never use unvalidated ML as a protective trip.")
    add("random_forest_demo","Random forest • editable 3 stumps",M,["x1","x2"],
        {"prediction":"((left1 if x1<=split1 else right1)+(left2 if x2<=split2 else right2)+(left3 if x1<=split3 else right3))/3"},
        {"split1":0,"split2":0,"split3":1,"left1":0,"right1":1,"left2":0,"right2":1,"left3":0,"right3":1},
        description="Three illustrative configurable decision stumps (one split per tree); untrained regression demo. Train larger forests in ML Studio.")
    return d

def validate_parameters(typ,p,initial):
    positive={"rated_primary_peak","rated_secondary_peak","ratio","Riso","rated_peak","leak_limit","cmti_limit","rated_voltage","rated_current","Rcharge","Vref","Iref","thermal_tau","trip_index"}
    nonneg={"Ciso","Rseries","ESR","Vf","dead_time","Ron","Vdrop","fsw","Eon","Eoff","Rd","Rline","Lline","delay_s","reset_index"}
    if typ not in NEW_TYPES:return
    for k,v in p.items():
        if k in positive and v<=0:raise ValueError(f"{k} must be positive")
        if k in nonneg and v<0:raise ValueError(f"{k} must be nonnegative")
    if typ=="isolated_forward" and not 0<p["dmax"]<1:raise ValueError("dmax must be between 0 and 1")
    if typ=="dc_link_precharge" and not 0<=p["ready_fraction"]<1:raise ValueError("ready_fraction must be in [0,1)")
    if typ=="complementary_pwm" and not 0<p["dead_time"]<p["period"]/2:raise ValueError("dead_time must be positive and below half the PWM period")
    if typ=="complementary_pwm" and p["Ts"]>p["dead_time"]:raise ValueError("PWM sample time Ts must not exceed dead_time")
    if typ=="overcurrent_trip" and p["limit"]<=0:raise ValueError("limit must be positive")
    if typ=="residual_current" and p["limit"]<=0:raise ValueError("limit must be positive")
    if typ=="voltage_window_trip" and not 0<=p["vmin"]<p["vmax"]:raise ValueError("require 0 <= vmin < vmax")
    if typ=="motor_overload" and p["reset_index"]>=p["trip_index"]:raise ValueError("reset_index must be below trip_index")
    if typ=="phase_loss_trip" and (not 0<p["min_ratio"]<1 or p["min_rms"]<=0 or p["warmup"]<0):raise ValueError("require 0 < min_ratio <1, positive min_rms and nonnegative warmup")
    if typ=="phase_fault" and (p["duration"]<0 or any(not 0<=p[k]<=1 for k in ("factor_a","factor_b","factor_c"))):raise ValueError("fault duration >=0 and factors between 0 and 1 required")
    for state in ("m2","theta","elapsed_s","blank_left","a2","b2","c2"):
        if state in initial and initial[state]<0:raise ValueError(f"{state} initial value must be nonnegative")
    for state in ("q","high","low","latched","alarm"):
        if state in initial and initial[state] not in (0,1):raise ValueError(f"{state} initial value must be 0 or 1")
    if typ=="complementary_pwm" and initial["high"] and initial["low"]:raise ValueError("both PWM initial gates cannot be on")

NEW_TYPES=set(definitions(lambda *args,**kwargs: {"outputs":{}}))
