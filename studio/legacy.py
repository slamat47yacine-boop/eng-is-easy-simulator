"""Thin form adapter for existing tools; run only user-selected commands."""
import argparse
import json
import sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument("task",choices=["math"])
    p.add_argument("payload")
    a=p.parse_args(); data=json.loads(a.payload)
    if a.task=="math":
        import ast
        import sympy as sp
        from .model import compile_expr
        tree=ast.parse(data["text"],mode="eval")
        names=sorted({n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}-{"sin","cos","tan","sqrt","abs","log","exp","tanh","pi","e"})
        symbols={n:sp.Symbol(n) for n in names}
        compile_expr(tree.body,names)
        def convert(n):
            if isinstance(n,ast.Constant):return sp.sympify(n.value)
            if isinstance(n,ast.Name):return {"pi":sp.pi,"e":sp.E,**symbols}[n.id]
            if isinstance(n,ast.UnaryOp):return -convert(n.operand) if isinstance(n.op,ast.USub) else convert(n.operand)
            if isinstance(n,ast.BinOp):
                x,y=convert(n.left),convert(n.right)
                if isinstance(n.op,ast.Add):return x+y
                if isinstance(n.op,ast.Sub):return x-y
                if isinstance(n.op,ast.Mult):return x*y
                if isinstance(n.op,ast.Div):return x/y
                if isinstance(n.op,ast.Pow):return x**y
            if isinstance(n,ast.Call) and isinstance(n.func,ast.Name):
                f={"sin":sp.sin,"cos":sp.cos,"tan":sp.tan,"sqrt":sp.sqrt,"abs":sp.Abs,"log":sp.log,"exp":sp.exp,"tanh":sp.tanh}.get(n.func.id)
                if f:return f(*map(convert,n.args))
            raise ValueError("This operation is not supported by the symbolic form")
        expr=convert(tree.body);v=sp.Symbol(data.get("arg","").strip() or "x")
        print("Expression:",expr,"\nSimplified:",sp.simplify(expr),"\nDerivative:",sp.diff(expr,v),"\nIntegral:",sp.integrate(expr,v),"\nLaTeX:",sp.latex(expr))
if __name__=="__main__":main()
