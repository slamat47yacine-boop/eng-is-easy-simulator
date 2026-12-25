import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path
from studio.model import LIBRARY,model_new,add_block,connect,compile_model,compile_expr,validate_spec,spec,save_model,load_model
from studio.engine import simulate
from studio import community
from studio.analysis import tracking

ROOT=Path(__file__).resolve().parents[2]
def configured(**cfg):
    m=model_new();m["config"].update(stop=1,step=.01,sample=.05,**cfg);return m
def block(m,typ,bid,params=None,initial=None):
    b=add_block(m,typ,block_id=bid);b["params"].update(params or {});b["initial"].update(initial or {});return b
def constant(m,name,value):block(m,"constant",name,{"value":value})
def rc(solver="rk4",step=.01):
    m=model_new();m["config"].update(stop=1,step=step,sample=.05,solver=solver)
    constant(m,"source",10);block(m,"rc","plant");connect(m,"source","y","plant","voltage");return m

class NativeTests(unittest.TestCase):
    def test_constant_gain(self):
        m=configured();constant(m,"source",3);block(m,"gain","gain",{"k":5});connect(m,"source","y","gain","u")
        r=simulate(m);self.assertTrue(all(v==15 for v in r.signals["gain.y"]))
    def test_integrator(self):
        m=configured();constant(m,"source",2);block(m,"integrator","integ");connect(m,"source","y","integ","u")
        r=simulate(m);self.assertLess(max(abs(y-2*t) for t,y in zip(r.time,r.signals["integ.y"])),1e-12)
    def test_rc_euler_convergence(self):
        a=10*(1-math.exp(-1));err=[]
        for h in (.05,.025):
            r=simulate(rc("euler",h));err.append(abs(r.signals["plant.capacitor_voltage"][-1]-a))
        self.assertLess(err[1],err[0]*.6)
    def test_rc_rk4(self):
        r=simulate(rc());self.assertAlmostEqual(r.signals["plant.capacitor_voltage"][-1],10*(1-math.exp(-1)),8)
    def test_rc_rk45(self):
        r=simulate(rc("rk45",.05));self.assertAlmostEqual(r.signals["plant.capacitor_voltage"][-1],10*(1-math.exp(-1)),8)
    def test_step_event(self):
        m=configured();block(m,"step","source",{"at":.37,"high":3});block(m,"integrator","integral");connect(m,"source","y","integral","u")
        for solver in ("rk4","rk45"):
            m["config"]["solver"]=solver;r=simulate(m);self.assertAlmostEqual(r.signals["integral.y"][-1],3*.63,9)
    def test_delay(self):
        r=simulate(load_model(ROOT/"examples/studio/digital_delay.json"));self.assertEqual(r.signals["delay.y"][0],0);self.assertEqual(r.signals["delay.y"][10],2)
    def test_motor_model(self):
        m=load_model(ROOT/"examples/studio/dc_motor_control.json");r=simulate(m);self.assertTrue(all(math.isfinite(x) for x in r.signals["motor.speed"]));self.assertGreater(r.signals["motor.speed"][-1],45)
    def test_induction_motor(self):
        m=load_model(ROOT/"examples/studio/induction_motor.json")
        r=simulate(m)
        self.assertTrue(all(math.isfinite(x) for v in r.signals.values() for x in v))
        self.assertGreater(r.signals["motor.rpm"][-1],0)
        m["blocks"][0]["params"]["peak"]=0
        r=simulate(m)
        self.assertTrue(all(x==0 for x in r.signals["motor.rpm"]))
        self.assertTrue(all(x==0 for x in r.signals["motor.ia"]))
    def test_mass_model(self):
        m=load_model(ROOT/"examples/studio/mass_spring.json");r=simulate(m);self.assertAlmostEqual(r.signals["plant.position"][-1],.5,delta=.08)
    def test_custom_if_and_lazy_branch(self):
        m=configured();constant(m,"source",0)
        d=spec("Safe conditional","Custom",["u"],{"y":"0"})
        d["logic"]="if u == 0:\n    y = 7\nelse:\n    y = 1/u"
        m["custom"]["test"]=d;block(m,"test","custom");connect(m,"source","y","custom","u")
        self.assertTrue(all(v==7 for v in simulate(m).signals["custom.y"]))
    def test_custom_state(self):
        m=configured();constant(m,"i",4);m["custom"]["myintegrator"]=spec("Custom integrator","Custom",["u"],{"output":"x"},states={"x":1},derivatives={"x":"u"});block(m,"myintegrator","dyn");connect(m,"i","y","dyn","u")
        self.assertAlmostEqual(simulate(m).signals["dyn.output"][-1],5)
    def test_feedback(self):
        m=configured();constant(m,"ref",1);block(m,"subtract","sum");block(m,"integrator","integ")
        connect(m,"ref","y","sum","a");connect(m,"integ","y","sum","b");connect(m,"sum","y","integ","u")
        self.assertAlmostEqual(simulate(m).signals["integ.y"][-1],1-math.exp(-1),8)
    def test_algebraic_loop(self):
        m=configured();block(m,"gain","a");block(m,"gain","b");connect(m,"a","y","b","u");connect(m,"b","y","a","u")
        with self.assertRaisesRegex(ValueError,"algebraic loop"):compile_model(m)
    def test_missing_input(self):
        m=configured();block(m,"gain","a")
        with self.assertRaisesRegex(ValueError,"required input"):compile_model(m)
    def test_division_failure(self):
        m=configured();constant(m,"a",1);constant(m,"b",0);block(m,"divide","d");connect(m,"a","y","d","a");connect(m,"b","y","d","b")
        with self.assertRaisesRegex(RuntimeError,"Division by zero"):simulate(m)
    def test_invalid_step(self):
        m=rc();m["config"]["step"]=0
        with self.assertRaises(ValueError):compile_model(m)
    def test_invalid_discrete_sample(self):
        m=load_model(ROOT/"examples/studio/digital_delay.json");m["blocks"][1]["params"]["Ts"]=0
        with self.assertRaises(ValueError):compile_model(m)
    def test_all_specs(self):
        for name,s in LIBRARY.items():
            with self.subTest(name=name):validate_spec(s)
    def test_custom_security(self):
        for expr in ['__import__("os").system("id")','x.__class__','[v for v in x]','open("secret")']:
            with self.subTest(expr=expr),self.assertRaises(ValueError):compile_expr(expr,["x"])
    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"model.json";m=rc("rk45");save_model(m,p);q=load_model(p);self.assertEqual(m,q)
            self.assertEqual(simulate(m).signals,simulate(q).signals)
    def test_tracking(self):
        m=configured();constant(m,"reference",100);constant(m,"response",99)
        r=simulate(m);metrics=tracking(r,"reference.y","response.y",2,0);self.assertTrue(metrics["all_samples_within_margin"]);self.assertEqual(metrics["rmse"],1)
        self.assertFalse(tracking(r,"reference.y","response.y",.1)["all_samples_within_margin"])
    def test_registry_opt_in(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"registry.sqlite3";p=community.make_package("mygain",LIBRARY["gain"])
            with self.assertRaises(PermissionError):community.install(p,path=path)
            with self.assertRaises(ValueError):community.install(p,True,"0"*64,path)
            digest=community.install(p,True,path=path);self.assertEqual(len(digest),64);self.assertEqual(community.installed(path)[0]["id"],"mygain")
            community.remove("mygain",path);self.assertEqual(community.installed(path),[])

class PlotTests(unittest.TestCase):
    def test_bode(self):
        from studio.plots import bode_values
        f,m,p=bode_values([1],[1,1],.1,10,3);self.assertAlmostEqual(f[1],1);self.assertAlmostEqual(m[1],-3.01029995664);self.assertAlmostEqual(p[1],-45)
    def test_paper_pdf(self):
        from studio.plots import print_mm_pdf
        r=simulate(rc())
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"paper.pdf";print_mm_pdf(p,r,["plant.capacitor_voltage"]);self.assertTrue(p.stat().st_size>1000)
            if importlib.util.find_spec("pypdf"):
                from pypdf import PdfReader
                box=PdfReader(str(p)).pages[0].mediabox
                self.assertAlmostEqual(float(box.width)*25.4/72,297,places=5);self.assertAlmostEqual(float(box.height)*25.4/72,210,places=5)
    def test_peak_decimation(self):
        import numpy as np
        from studio.plots import peak_indices
        y=np.zeros(20000);y[1234]=100;y[1235]=-100
        idx=peak_indices(y);self.assertIn(1234,idx);self.assertIn(1235,idx)

@unittest.skipUnless(importlib.util.find_spec("sklearn"),"scikit-learn optional")
class MLTests(unittest.TestCase):
    def train(self,kind,task):
        import csv
        from studio.ml import train_csv
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"demo.csv"
            with p.open("w",newline="") as f:
                wr=csv.writer(f);wr.writerow(["a","b","y"])
                for i in range(100):wr.writerow([i/20, (i%7)/5, 1 if i>=50 else 0] if task=="binary" else [i/20,(i%7)/5, i/10+(i%7)/5])
            s=train_csv(p,"y",kind=kind,task=task,trees=8,depth=3,neurons=8)
            for fixture in s["ml"]["verification_fixture"][:3]:
                m=configured();m["custom"]["trained"]=s
                for i,x in enumerate(fixture["inputs"]):constant(m,f"x{i}",x)
                block(m,"trained","ml")
                for i in range(len(fixture["inputs"])):connect(m,f"x{i}","y","ml",f"x{i+1}")
                r=simulate(m);out="ml.prediction" if task=="regression" else "ml.probability_class1"
                self.assertAlmostEqual(r.signals[out][0],fixture["expected"],places=6)
    def test_forest_native_regression(self):self.train("forest","regression")
    def test_mlp_native_regression(self):self.train("mlp","regression")
    def test_forest_native_binary(self):self.train("forest","binary")
    def test_mlp_native_binary(self):self.train("mlp","binary")

if __name__=="__main__":unittest.main()
