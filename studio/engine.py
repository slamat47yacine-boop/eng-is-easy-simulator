"""Native executable build and subprocess orchestration."""
import csv
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from .model import compile_model

ROOT=Path(__file__).resolve().parents[1]
@dataclass
class Result:
    time: list
    signals: dict
    solver: str
    diagnostics: str
    config: dict
    def export_csv(self,path):
        with open(path,"w",newline="",encoding="utf-8") as f:
            writer=csv.writer(f); writer.writerow(["time",*self.signals])
            writer.writerows(zip(self.time,*self.signals.values()))

def build_engine():
    if getattr(sys,"frozen",False): return ROOT/("eais-engine.exe" if os.name=="nt" else "eais-engine")
    src=Path(__file__).with_name("engine.cpp")
    hash_=hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    build=ROOT/".studio-build";build.mkdir(exist_ok=True)
    dest=build/f"eais-engine-{hash_}{'.exe' if os.name=='nt' else ''}"
    if dest.is_file() and os.access(dest,os.X_OK): return dest
    compiler=shutil.which("g++") or shutil.which("c++")
    if not compiler: raise RuntimeError("Install a C++20 compiler, e.g. sudo apt install g++")
    tmp=build/f"engine-{hash_}-{os.getpid()}.tmp"
    command=[compiler,"-std=c++20","-O2","-Wall","-Wextra",str(src),"-o",str(tmp)]
    if os.name=="nt": command.insert(1,"-static")
    completed=subprocess.run(command,capture_output=True,text=True,timeout=180,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if completed.returncode:
        tmp.unlink(missing_ok=True);raise RuntimeError("C++ compilation failed:\n"+completed.stderr)
    tmp.replace(dest)
    return dest

def simulate(model,cancel=None,timeout=180):
    data,headers,cfg=compile_model(model)
    exe=build_engine()
    with tempfile.TemporaryDirectory(prefix="eais-sim-") as temp:
        root=Path(temp); graph=root/"model.txt"; output=root/"result.csv"
        graph.write_text(data,encoding="utf-8")
        p=subprocess.Popen([str(exe),str(graph),str(output)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        start=time.monotonic()
        try:
            while True:
                if cancel is not None and cancel.is_set(): raise RuntimeError("Simulation cancelled")
                if timeout and time.monotonic()-start>timeout: raise RuntimeError("Simulation wall-clock timeout")
                try:
                    _,err=p.communicate(timeout=.15);break
                except subprocess.TimeoutExpired: pass
        finally:
            if p.poll() is None:
                p.terminate()
                try:p.communicate(timeout=2)
                except subprocess.TimeoutExpired:p.kill();p.communicate()
        if p.returncode: raise RuntimeError(err.strip() or "Native solver failed")
        times=[];signals={key:[] for key in headers[1:]}
        with output.open() as f:
            for row in csv.reader(f):
                if len(row)!=len(headers): raise RuntimeError("Malformed native result")
                times.append(float(row[0]))
                for key,v in zip(signals,row[1:]): signals[key].append(float(v))
        if not times: raise RuntimeError("No native results")
        return Result(times,signals,cfg["solver"],err.strip(),cfg)
