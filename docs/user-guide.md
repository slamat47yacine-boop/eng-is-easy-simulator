# ENG is easy user guide

## First model

Studio opens with a DC motor speed-control example. Choose **Simulation → Examples → RC step response** (file names may be shown), then **Settings**, select RK4 or RK45, choose the start/end time, step and output interval, and click **Validate** then **Run C++**. Scope signals can be selected in the results panel. Hover for recorded coordinates, click two points for differences, and export CSV or graph images. Export millimeter-paper PDF for real 1 mm spacing when printed on A4 at 100% (disable scale-to-fit).

To make a model, click New, search the library, double-click blocks (or drag into the canvas), click an output then an input to wire them, select a block and edit its numeric parameters/initial states in the inspector. Apply changes and validate. Right-click for selected-block actions. Drag pane dividers to resize, toggle panels, swap the library and inspector, swap the graph vertically, or detach the plot. Save as JSON. Model coordinates use directed scalar signal ports.

## Numerics

* Euler and RK4 are fixed step; RK45 is an adaptive Dormand–Prince 5(4) pair.
* Step controls integration; output interval controls recorded samples. For RK45, min/max step and atol/rtol control the scaled local error estimate. Fixed solvers do not estimate local error.
* Tracking error margins are separate from solver tolerances. Use reference and response signals to calculate MAE, RMSE, IAE, ISE, ITAE, and sampled pass/fail, with an absolute and percentage margin. Passing sampled tolerance is not a continuous-time guarantee. 
* Convergence checks, parameter validation, explicit solver tolerances and output resolution remain the user's responsibility. Ideal switching, stiffness, unmodeled losses and plant discontinuities may require a more suitable solver or a smaller maximum step.

## Custom blocks

Open Custom blocks and edit the sample. Example JSON:

```json
{
  "label": "Thermal cutoff",
  "inputs": ["temperature", "voltage"],
  "parameters": {"limit": 85},
  "outputs": {"command": "voltage", "alarm": "0"},
  "logic": "if temperature >= limit:\n    command = 0\n    alarm = 1\nelse:\n    command = voltage\n    alarm = 0",
  "units": {"temperature": "°C", "voltage": "V", "command": "V"}
}
```

Continuous states use `"states":{"x":0},"derivatives":{"x":"u"}` with input u and output expression x. Discrete states use `"states":{"q":0},"updates":{"q":"u"},"parameters":{"Ts":0.1},"sample_time":"Ts"`. All states must have exactly one derivative or update. Expressions support scalar arithmetic, comparison, Boolean operations, conditional expressions and approved math functions. Logic allows assignment to declared outputs and if/elif/else, not arbitrary Python, loops, file access or imports. Output names cannot be used as intermediate variables; express those equations in terms of inputs, parameters and states. Real algebraic loops are rejected. Units are metadata; mismatched explicitly declared port units are rejected, but dimensional analysis and automatic conversions are not implemented.

## ML

Install optional ML dependencies with `./setup_studio.sh --ml`. In ML Studio choose a numeric CSV, enter feature columns and a target column, select regression or binary classification, and train a forest or one-hidden-layer tanh MLP. A holdout split and metrics are shown. Add the trained block to the model and wire feature inputs x1, x2, etc.; the learned parameters/thresholds run as equations in C++ without loading pickles. Feature ordering and class mapping are recorded. MLP convergence and test-set performance must be reviewed. For forests the C++ double-precision threshold comparison can differ near boundaries from scikit-learn's float32 inference. Models can include a small reproducibility fixture containing training-dataset holdout samples: review/remove private data before sharing model JSON. Community package exports omit this ML fixture.

## Frequency response

Enter a transfer function's numerator and denominator coefficients in descending powers of s in the Bode tab, select rad/s or Hz and a positive logarithmic frequency range, and plot. Display shows dB/degree grid, crosshair positions and estimates of crossing frequencies/margins. Example: numerator `1`, denominator `1 1` gives -3.0103 dB and -45° at 1 rad/s. Margin estimates depend on chosen frequency grid and are not a stability proof. This tab analyzes an explicitly supplied transfer function, not an automatic linearization of an arbitrary model.

## Community registry

The local SQLite registry lives in ~/.local/share/eng-is-easy/blocks.sqlite3. Export custom blocks to JSON with a declared license and optional author. Submit the reviewed file separately through a repository contribution. A catalog can be published as an HTTPS JSON array of metadata records containing id, name, version, license, sha256, and description. Digest = SHA-256 of canonical JSON as produced by studio.community.canonical. Refresh explicitly to update metadata. Install a separately obtained local package only after approving the review prompt. A matching catalog digest is checked; no automatic installation, code execution, upload, hosted moderation or verified signatures. Treat unreviewed equations as untrusted engineering models.

## Symbolic mathematics

The Engineering tools tab provides an offline restricted symbolic calculator. It does not connect to the original assistant or require API credentials.

## Headless command and tests

```bash
.studio-venv/bin/python -m studio.cli examples/studio/rc_step.json --output rc.csv
.studio-venv/bin/python -m studio.cli examples/studio/induction_motor.json --validate-only
.studio-venv/bin/python -m unittest discover -s tests/studio -v
```

See feature-status.md and engineering.md for scope and verification limitations. The alpha is for education/prototyping, not validated for safety-critical or industrial production decisions.
