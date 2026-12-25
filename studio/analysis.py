"""Tracking error metrics on the original sampled data."""
import numpy as np

def tracking(result,reference,response,percentage=2.0,absolute=0.0):
    t=np.asarray(result.time,dtype=float)
    r=np.asarray(result.signals[reference],dtype=float);y=np.asarray(result.signals[response],dtype=float)
    if percentage<0 or absolute<0 or not np.isfinite([percentage,absolute]).all():raise ValueError("Error margins must be nonnegative and finite")
    error=y-r;ae=np.abs(error);tol=absolute+np.abs(r)*percentage/100
    ok=ae<=tol
    integral=lambda a:float(np.trapezoid(a,t)) if hasattr(np,"trapezoid") else float(np.trapz(a,t))
    near_zero=np.maximum(1,np.max(np.abs(r)))*1e-12
    good=np.abs(r)>near_zero
    return {"reference":reference,"response":response,"percent_margin":percentage,"absolute_margin":absolute,
            "mae":float(ae.mean()),"rmse":float(np.sqrt(np.mean(error*error))),"max_abs_error":float(ae.max()),
            "final_error":float(error[-1]),"iae":integral(ae),"ise":integral(error*error),"itae":integral((t-t[0])*ae),
            "mean_abs_relative_error_pct":float((ae[good]/np.abs(r[good])).mean()*100) if good.any() else None,
            "excluded_near_zero_reference_samples":int((~good).sum()),"sample_count":len(t),
            "outside_margin_samples":int((~ok).sum()),"within_margin_percent_of_samples":float(ok.mean()*100),
            "all_samples_within_margin":bool(ok.all())}
