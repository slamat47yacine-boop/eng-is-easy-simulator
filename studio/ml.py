"""Train small, exportable RF/MLP models. Native inference uses validated equations.
No pickle files or arbitrary Python execution.
"""
import csv
import json
import math
import re
import warnings
from pathlib import Path
from .model import spec,validate_spec

def train_csv(path,target,features=None,kind="forest",task="regression",seed=42,trees=12,depth=4,neurons=12):
    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.ensemble import RandomForestRegressor,RandomForestClassifier
    from sklearn.neural_network import MLPRegressor,MLPClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import mean_absolute_error,mean_squared_error,r2_score,accuracy_score,precision_recall_fscore_support,confusion_matrix
    path=Path(path)
    if not path.is_file() or path.stat().st_size>20_000_000:raise ValueError("Choose a regular CSV file of at most 20 MB")
    if task not in ("regression","binary"):raise ValueError("Unsupported ML task")
    if not 0<=seed<=2**32-1:raise ValueError("Seed must be in 0..2^32-1")
    with open(path,newline="",encoding="utf-8-sig") as f:
        r=csv.DictReader(f)
        if not r.fieldnames or len(r.fieldnames)>128 or len(r.fieldnames)!=len(set(r.fieldnames)): raise ValueError("CSV requires unique header names")
        if target not in r.fieldnames: raise ValueError("Target column not found")
        features=features or [n for n in r.fieldnames if n!=target]
        if target in features or len(set(features))!=len(features) or not features or any(n not in r.fieldnames for n in features) or len(features)>32:
            raise ValueError("Choose 1–32 unique numeric features, excluding the target")
        rows=[]
        for i,row in enumerate(r):
            if i>=100000: raise ValueError("Dataset limit: 100,000 rows")
            if None in row or any(row[n] is None for n in r.fieldnames):raise ValueError(f"Malformed CSV row {i+2}")
            rows.append(row)
    if len(rows)<20: raise ValueError("Use at least 20 labeled rows; more may be necessary for valid evaluation")
    X=np.array([[float(row[n]) for n in features] for row in rows],dtype=float)
    y=np.array([float(row[target]) if task=="regression" else row[target] for row in rows])
    if not np.isfinite(X).all() or (task=="regression" and not np.isfinite(y).all()): raise ValueError("Nonfinite data")
    if task not in ("regression","binary"): raise ValueError("Supported tasks: regression and binary classification")
    if task=="binary" and len(set(y))!=2: raise ValueError("Binary classification requires exactly two classes")
    if not 1<=trees<=32 or not 1<=depth<=6 or not 1<=neurons<=32: raise ValueError("Export limits: 1–32 trees/neurons, depth 1–6")
    Xtr,Xte,ytr,yte=train_test_split(X,y,test_size=.25,random_state=seed,stratify=y if task=="binary" else None)
    names=[f"x{i+1}" for i in range(len(features))]
    fmt=lambda x:format(float(x),".17g")
    if kind=="forest":
        cls=RandomForestRegressor if task=="regression" else RandomForestClassifier
        estimator=cls(n_estimators=trees,max_depth=depth,random_state=seed,n_jobs=1)
        estimator.fit(Xtr,ytr);pred=estimator.predict(Xte)
        def tree_expr(tree,i):
            if tree.children_left[i]==tree.children_right[i]:
                values=tree.value[i].ravel()
                return fmt(values[0] if task=="regression" else values[1]/sum(values))
            return f"ifelse({names[tree.feature[i]]}<={fmt(tree.threshold[i])},{tree_expr(tree,tree.children_left[i])},{tree_expr(tree,tree.children_right[i])})"
        expr="("+"+".join(tree_expr(a.tree_,0) for a in estimator.estimators_)+f")/{len(estimator.estimators_)}"
        importance=dict(zip(features,map(float,estimator.feature_importances_)))
        # sklearn tree thresholds route float32 inputs internally. This native
        # export compares double input to saved thresholds; boundary cases may differ.
        boundary_note="Tree split comparisons use float64 in the native engine; exact near-threshold float32 behavior may differ."
    elif kind=="mlp":
        scaler=StandardScaler().fit(Xtr)
        cls=MLPRegressor if task=="regression" else MLPClassifier
        estimator=cls(hidden_layer_sizes=(neurons,),activation="tanh",solver="adam",max_iter=600,random_state=seed)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            estimator.fit(scaler.transform(Xtr),ytr)
        pred=estimator.predict(scaler.transform(Xte))
        inputs=[f"(({n}-{fmt(m)})/{fmt(sd)})" for n,m,sd in zip(names,scaler.mean_,scaler.scale_)]
        hidden=[]
        for j in range(neurons):
            hidden.append("tanh("+fmt(estimator.intercepts_[0][j])+"+"+"+".join(f"({fmt(estimator.coefs_[0][i,j])})*{x}" for i,x in enumerate(inputs))+")")
        expr="("+fmt(estimator.intercepts_[1][0])+"+"+"+".join(f"({fmt(estimator.coefs_[1][i,0])})*{x}" for i,x in enumerate(hidden))+")"
        if task=="binary":expr="sigmoid("+expr+")"
        importance={};boundary_note="One tanh hidden layer; classification uses a sigmoid output."
    else:raise ValueError("Choose forest or mlp")
    if task=="regression":
        metrics={"mae":float(mean_absolute_error(yte,pred)),"rmse":float(math.sqrt(mean_squared_error(yte,pred))),"r2":float(r2_score(yte,pred))}
        outputs={"prediction":expr};classes=[]
    else:
        classes=list(map(str,estimator.classes_))
        p,r,f,_=precision_recall_fscore_support(yte,pred,average="binary",pos_label=estimator.classes_[1],zero_division=0)
        metrics={"accuracy":float(accuracy_score(yte,pred)),"precision":float(p),"recall":float(r),"f1":float(f),"confusion_matrix":confusion_matrix(yte,pred,labels=estimator.classes_).tolist()}
        outputs={"probability_class1":expr,"class_index":f"1 if ({expr})>0.5 else 0"}
    block=spec("Random forest" if kind=="forest" else "Neural network (MLP)","ML",names,outputs,description=boundary_note)
    block["ml"]={"kind":kind,"task":task,"features":dict(zip(names,features)),"target":target,"classes":classes,"seed":seed,
                 "train_rows":len(Xtr),"test_rows":len(Xte),"metrics":metrics,"feature_importance":importance,"training_warnings":[str(w.message) for w in caught] if kind=="mlp" else []}
    validate_spec(block)
    # Return a small reproducibility fixture to verify native inference.
    if task=="regression": expected=pred
    else: expected=estimator.predict_proba(Xte if kind=="forest" else scaler.transform(Xte))[:,1]
    block["ml"]["verification_fixture"]=[{"inputs":list(map(float,x)),"expected":float(v)} for x,v in zip(Xte[:8],expected[:8])]
    return block
