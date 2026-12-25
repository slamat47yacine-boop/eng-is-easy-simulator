"""Conservative design-review prompts, not safety approval or standards compliance."""
from .model import LIBRARY, get_spec, model_new
MACHINES={"dc_motor","pmsm","induction_motor"}
ISOLATION={"ideal_transformer","transformer_isolated_3ph","isolated_forward"}
PROTECT={"overcurrent_trip","motor_overload","phase_loss_trip","voltage_window_trip","residual_current","protection","gate_interlock"}
POWER_PORTS={"voltage","va","vb","vc","vd","vq"}
def design_review(model,result=None):
    blocks={b["id"]:b for b in model["blocks"]}
    links=model["links"]; cfg={**model_new()["config"],**model.get("config",{})}; messages=[]
    def add(severity,block,text):messages.append((severity,block,text))
    incoming={}
    outgoing={}
    for l in links:
        incoming.setdefault(l["target"],[]).append(l)
        outgoing.setdefault((l["source"],l["out"]),[]).append(l)
    def upstream(bid):
        # This is only reachability in a causal graph, not proof of physical isolation.
        seen=set();stack=[l["source"] for l in incoming.get(bid,[]) if l["in"] in POWER_PORTS]
        while stack:
            k=stack.pop()
            if k in seen or k not in blocks:continue
            seen.add(k)
            stack.extend(l["source"] for l in incoming.get(k,[]))
        return seen
    for bid,b in blocks.items():
        typ=b["type"];s=get_spec(model,typ);p={**s["parameters"],**b.get("params",{})}
        if typ in MACHINES:
            ancestors=upstream(bid)
            if not any(blocks[k]["type"] in ISOLATION for k in ancestors):
                add("REVIEW",bid,"No power-isolation model detected upstream. Determine whether isolation is required for the actual architecture; absence here is not a finding of noncompliance.")
            else:add("INFO",bid,"An isolation block is reachable in the signal graph. This does not prove galvanic separation for a real circuit.")
            if not any(blocks[k]["type"] in PROTECT for k in ancestors):
                add("REVIEW",bid,"No modeled upstream protection/interlock path detected. Consider explicit trips, power-stage behavior and failure responses.")
        if typ in PROTECT:
            alarm_ports=set(s["outputs"])&{"alarm","trip","permit","conflict","enabled"}
            if not any(outgoing.get((bid,o)) for o in alarm_ports):add("REVIEW",bid,"Protection outputs are not connected; the simulated alarm cannot affect another block.")
        if typ in {"isolation_barrier","isolated_gate","transformer_isolated_3ph","switch_losses","dc_link","diode_drop","cable_drop","isolated_forward"}:
            add("REVIEW",bid,"Ratings/parameters are illustrative until replaced by traceable device or measured values. Check operating range independently.")
        if typ in {"pwm","complementary_pwm"}:
            q=p.get("period",.001)
            if cfg["sample"]>q/20:add("REVIEW",bid,"Output interval exceeds 1/20 PWM period; recorded waveform can alias. Refine sampling and verify convergence.")
            if typ=="pwm" and (cfg["max_step"] if cfg["solver"]=="rk45" else cfg["step"])>q/20:
                add("REVIEW",bid,"Integration step can miss varying-duty switching events; perform step refinement. This is not event-localized device simulation.")
            if typ=="complementary_pwm" and cfg["sample"]>p["dead_time"]:
                add("REVIEW",bid,"Output interval is larger than modeled blank time; recorded samples cannot verify every blank interval.")
        if s.get("updates") and cfg["sample"]>p[s["sample_time"]]:
            add("INFO",bid,"Output recording is coarser than this discrete block's sample time.")
        if s.get("category")=="ML":
            if typ in {"neural_network","random_forest_demo"}:add("REVIEW",bid,"Editable demo model has no fitted validation metrics; predictions are not qualified for control or protection.")
            else:add("REVIEW",bid,"Review dataset provenance, holdout metrics, out-of-distribution behavior and independent fallback. Never treat ML as a certified protective trip.")
        if result is not None:
            for port in set(s["outputs"])&{"alarm","trip","overvoltage","overrating","thermal_alarm","cmti_alarm","current_alarm","overcurrent","conflict","both_on"}:
                values=result.signals.get(bid+"."+port,[])
                if any(v!=0 for v in values):add("OBSERVED",bid,f"{port} asserted in recorded simulation samples.")
    if not messages:add("INFO","Model","No configured review rules matched this model. This is not a finding of safety or model accuracy.")
    return messages
