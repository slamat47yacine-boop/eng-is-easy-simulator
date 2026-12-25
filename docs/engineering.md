# ENG is easy 2.1 alpha — Electrical & reliability update

ENG is easy is an independent local engineering simulator.

## New models (25, total 96 built-in definitions)

- Isolation/interface: ideal three-phase transformer voltage mapping, R-C leakage/stress monitor, sampled isolated gate command (CMTI), averaged isolated forward converter.
- Power electronics: diode bridge voltage mapping, DC link with ESR/energy, RC precharge path, averaged 3-phase inverter, state-based sampled complementary PWM with blank interval, gate conflict interlock, simplified semiconductor conduction/switching loss and lumped thermal state, diode forward-loss proxy, LC output filter.
- Electrical: cable voltage-drop/loss proxy and exponentially windowed voltage/current RMS.
- Fault and protection: sampled voltage window trip, delayed latched overcurrent, residual current alarm, I-squared thermal proxy motor overload, phase loss/imbalance latch, three-phase contactor-like voltage command, scheduled phase sag/loss.
- ML: directly placeable untrained 2→3→1 neural network with editable weights and three-stump forest demo. ML Studio can still train real models from local CSV, and now directly inserts the trained block onto the canvas. The untrained demos are illustrative only.

Electrical symbols are block pictograms (R, C, L, AC sources, motor, transformer, diode, bridge, switch, breaker, meters, neural network, etc.). Connections remain directed signal ports, not bidirectional physical circuit terminals. The parameter inspector and text/review panels scroll.

## Start here

1. Open Studio, choose Examples → Protected Motor Drive.
2. Validate, then Run C++. The example imposes a phase sag/loss at 0.4 s; the phase relay latches at about 0.444 s with the included output sampling. The contactor block sets modeled applied voltage to zero. This does **not** model opening a power circuit, electrical isolation, stored energy or real equipment shutdown.
3. Click Design review. Review prompts include presence/absence of upstream isolation and protection blocks, disconnected alarms, illustrative ratings, coarse PWM sampling, and recorded alarm assertions if the current results match the model. Reachability is not proof of galvanic separation or protective coordination.
4. Try Deadtime PWM. Scope high/low signals have no simultaneous on state and a state-based sampled blank interval after opposite transitions. Integration, recording cadence and sample clocks are distinct. The demo does not cover semiconductor switching transients.
5. Search Neural network or Random forest, place the editable models, or use ML Studio to train and directly place a learned model.

## Security and limitations

- Custom expressions remain a restricted AST/equation language; bounds on nesting, node count, expression and conditional logic size have been strengthened. No arbitrary Python or native plugins run through the block compiler.
- CSV training file and row/column limits, malformed-row checks and seed validation. Learned block definitions placed through the UI omit private holdout sample fixtures. Model weights and feature names may still be sensitive; review before sharing.
- Full package inspection and explicit approval; built-in IDs cannot be overwritten; registry packages capped at 2 MB; catalog refresh requires HTTPS with no embedded credentials and blocks cross-origin/insecure redirects. The local registry is created user-only where supported. No hosted signing service or independent code security audit.
- Symbolic mathematics runs offline; original assistant API-backed tools are intentionally excluded. Model JSON is privately/atomically saved using a unique temporary file.
- The program is an engineering prototype, not a certified electrical protection, DAE circuit, semiconductor switching, or industrial real-time simulation system. It does not determine real insulation requirements, compliance, safe wiring, actual fault currents, arc hazards, safe operating area, or certified trip settings. Default ratings and delay values are examples. For work, establish independent benchmark cases, documented vendor-data parameters, uncertainty/error bounds, convergence studies and qualified review before applying findings to equipment.
- No new live GUI test was possible in the build environment (no display); symbol draws were exercised with a canvas test double and all Python GUI code imports/compiles. Real WSL desktop interaction still needs testing.

## Validation

53 automated tests passed in the build environment, including structural validation of all 96 current block definitions, all 25 new models executed with finite outputs, phase loss/latch feedback, PWM non-overlap and sampled blank time, RC precharge analytical result, DC-link energy, transformer ratio and stress, leakage estimate, forward equilibrium, neural-network/forest math, security and original numerical regression tests. Examples use simplified equations and are not independently certified equipment models.

Run the test suite in your environment:

```bash
cd ~/ENG-is-easy-simulator
.studio-venv/bin/python -m unittest discover -s tests/studio -v
```
