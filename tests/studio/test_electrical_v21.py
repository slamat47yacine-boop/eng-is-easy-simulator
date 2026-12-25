import math
import tempfile
from pathlib import Path
import unittest
from studio.model import LIBRARY,model_new,add_block,connect,compile_model,load_model,compile_expr,logic_outputs
from studio.electrical import NEW_TYPES
from studio.engine import simulate
from studio.review import design_review
from studio.symbols import MAP,draw_icon
from studio import community
ROOT=Path(__file__).resolve().parents[2]
def model(typ,inputs,params=None,initial=None,stop=.05,step=.001,sample=.001):
    m=model_new();m["config"].update(stop=stop,step=step,sample=sample,max_step=step)
    s=add_block(m,typ,block_id="device");s["params"].update(params or {});s["initial"].update(initial or {})
    for i,(port,val) in enumerate(inputs.items()):
        src=add_block(m,"constant",block_id=f"source{i}");src["params"]["value"]=val
        connect(m,src["id"],"y","device",port)
    return m
def output(m,key):return simulate(m).signals["device."+key][-1]
class ElectricalTests(unittest.TestCase):
    def test_all_new_native(self):
        for typ in NEW_TYPES:
            with self.subTest(typ=typ):
                spec=LIBRARY[typ]; m=model(typ,{k:0 for k in spec["inputs"]},stop=.002,step=.0001,sample=.0002)
                r=simulate(m);self.assertTrue(all(math.isfinite(x) for v in r.signals.values() for x in v))
    def test_transformer_ratio_stress(self):
        m=model("transformer_isolated_3ph",{"va":100,"vb":-40,"vc":-60},{"ratio":2,"rated_secondary_peak":150})
        r=simulate(m);self.assertEqual(r.signals["device.sa"][-1],200);self.assertEqual(r.signals["device.overrating"][-1],1)
    def test_barrier_leakage(self):
        m=model("isolation_barrier",{"vcm":200,"dvcm_dt":1000},{"Riso":1e6,"Ciso":1e-8})
        self.assertAlmostEqual(output(m,"leakage"),.00021,12)
    def test_barrier_invalid(self):
        m=model("isolation_barrier",{"vcm":0,"dvcm_dt":0},{"Riso":0})
        with self.assertRaises(ValueError):compile_model(m)
    def test_three_phase_bridge(self):
        m=model("bridge_rectifier_3ph",{"va":100,"vb":-30,"vc":-70},{"Vf":1})
        self.assertAlmostEqual(output(m,"vdc"),168)
    def test_dc_link_energy(self):
        m=model("dc_link",{"source_current":2,"load_current":0},{"C":.1,"ESR":.1},stop=.5)
        r=simulate(m);self.assertAlmostEqual(r.signals["device.vdc"][-1],10.2,10);self.assertAlmostEqual(r.signals["device.stored_energy"][-1],5,10)
    def test_precharge_analytical(self):
        m=model("dc_link_precharge",{"vin":100,"enable":1,"load_current":0},{"Rcharge":10,"C":.1},stop=1)
        self.assertAlmostEqual(output(m,"voltage"),100*(1-math.exp(-1)),8)
    def test_forward_equilibrium(self):
        m=model("isolated_forward",{"vin":100,"duty":.4,"load_current":1},{"ratio":.25,"Rseries":.05},{"i":1,"v":9.95})
        self.assertAlmostEqual(output(m,"voltage"),9.95,10)
    def test_inverter_sum_zero(self):
        m=model("inverter_3ph_average",{"vdc":300,"da":.8,"db":.3,"dc":.1,"enable":1})
        r=simulate(m);self.assertAlmostEqual(sum(r.signals["device."+p][-1] for p in ("va","vb","vc")),0,10)
    def test_pwm_no_overlap_and_blank(self):
        m=load_model(ROOT/"examples/studio/deadtime_pwm.json");r=simulate(m)
        hi=r.signals["pwm.gate_hi"];lo=r.signals["pwm.gate_lo"]
        self.assertFalse(any(a and b for a,b in zip(hi,lo)))
        self.assertTrue(any(hi));self.assertTrue(any(lo))
        last_gate=0;last_index=0;changes=0
        for i,(a,b) in enumerate(zip(hi,lo)):
            gate=1 if a else -1 if b else 0
            if gate:
                if last_gate and gate!=last_gate:
                    changes+=1;self.assertGreaterEqual(r.time[i]-r.time[last_index],4.999e-5)
                last_gate=gate;last_index=i
        self.assertGreater(changes,1)
    def test_invalid_pwm_time(self):
        m=model("complementary_pwm",{"duty":.5,"enable":1},{"Ts":.002})
        with self.assertRaisesRegex(ValueError,"sample time"):compile_model(m)
    def test_interlock_conflict(self):
        m=model("gate_interlock",{"high_request":1,"low_request":1,"enable":1})
        r=simulate(m);self.assertEqual(r.signals["device.conflict"][-1],1);self.assertEqual(r.signals["device.gate_hi"][-1],0);self.assertEqual(r.signals["device.gate_lo"][-1],0)
    def test_loss_thermal(self):
        m=model("switch_losses",{"current":10,"vbus":400,"duty":.5,"ambient":25},{"Ron":.02,"Vdrop":1,"fsw":1000,"Eon":.001,"Eoff":.002})
        r=simulate(m);self.assertAlmostEqual(r.signals["device.conduction_loss"][-1],6);self.assertAlmostEqual(r.signals["device.switching_loss"][-1],3);self.assertGreater(r.signals["device.junction_temperature"][-1],25)
    def test_overcurrent_latch(self):
        m=model("overcurrent_trip",{"current":20,"reset":0},{"limit":10,"delay_s":.02},stop=.05)
        r=simulate(m);self.assertEqual(r.signals["device.trip"][0],0);self.assertEqual(r.signals["device.trip"][-1],1);self.assertEqual(r.signals["device.permit"][-1],0)
    def test_protected_motor(self):
        m=load_model(ROOT/"examples/studio/protected_motor_drive.json");r=simulate(m)
        self.assertTrue(any(r.signals["phase_relay.trip"]));self.assertEqual(r.signals["phase_relay.trip"][100],0);self.assertTrue(any(r.signals["contactor.closed"]));self.assertEqual(r.signals["contactor.closed"][-1],0)
        self.assertTrue(any(x[0]=="OBSERVED" and x[1]=="phase_relay" for x in design_review(m,r)))
    def test_nn_exact(self):
        m=model("neural_network",{"x1":.2,"x2":.4})
        self.assertAlmostEqual(output(m,"prediction"),math.tanh(.2)+math.tanh(.4),12)
    def test_forest_stumps_exact(self):
        m=model("random_forest_demo",{"x1":.5,"x2":-.1})
        self.assertAlmostEqual(output(m,"prediction"),1/3,14)
    def test_review_missing_isolation(self):
        m=load_model(ROOT/"examples/studio/dc_motor_control.json")
        self.assertTrue(any("No power-isolation" in x[2] for x in design_review(m)))
    def test_symbol_drawing(self):
        class CanvasRecorder:
            def __init__(self):self.calls=[]
            def __getattr__(self,k):
                if k.startswith("create_"):return lambda *a,**kw:self.calls.append(k)
                raise AttributeError(k)
        for symbol in set(MAP.values())|{"forest"}:
            c=CanvasRecorder();draw_icon(c,symbol,10,10,1,"white","block")
            self.assertTrue(c.calls,symbol)
    def test_deep_expression_rejected(self):
        with self.assertRaises(ValueError):compile_expr("+".join(["x"]*220),["x"])
    def test_logic_size_rejected(self):
        with self.assertRaises(ValueError):logic_outputs({"y":"1"}," "*32001)
    def test_registry_override_rejected(self):
        p=community.make_package("gain",LIBRARY["gain"])
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):community.install(p,True,path=Path(t)/"db.sqlite")
    def test_registry_https_credentials_rejected(self):
        with self.assertRaises(ValueError):community.refresh_catalog("https://user:secret@example.invalid")
