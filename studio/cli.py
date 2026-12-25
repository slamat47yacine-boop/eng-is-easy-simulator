"""Offline native simulation from the shell (no external AI agent)."""
import argparse
from .model import load_model,compile_model
from .engine import simulate
def main():
    p=argparse.ArgumentParser(description="ENG is easy native simulation engine")
    p.add_argument("model")
    p.add_argument("--output",default="simulation.csv")
    p.add_argument("--validate-only",action="store_true")
    a=p.parse_args()
    try:
        m=load_model(a.model)
        if a.validate_only:compile_model(m);print("Structural validation passed");return
        result=simulate(m);result.export_csv(a.output);print(f"{len(result.time)} output samples • {result.diagnostics}\nSaved {a.output}")
    except Exception as e: p.exit(1,f"Error: {e}\n")
if __name__=="__main__":main()
