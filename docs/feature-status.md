# Feature status — 2.0 alpha

| Area | Implemented in source | Scope / limitations |
| --- | --- | --- |
| Desktop | Tk/ttk, library, editor, port wiring, settings, inspector, save/load, pane swapping/resizing/hiding and plot detachment | Actual WSL display/GUI interaction requires a real-device acceptance test; not a copy of any commercial UI. |
| Native solver | C++20, Euler, RK4, adaptive RK45, continuous states, sampled updates, known source step events, validation/diagnostics, CSV | Causal scalar signal model, not general acausal circuits/DAEs; no stiff/implicit solver, general zero-crossing event locator, or hard real-time capability. |
| Electrical/automation | 96 block definitions: signal sources, math, logic, control, electrical causal R/L/C and series RC/RL/RLC, three-phase transforms and power, DC/PMSM/induction machines, ideal transformers, averaged converters, PWM, simple thermal protection, sampled timers, edges, counter, diagnostic fault/bias | Educational simplified models. No validated switching semiconductor network, magnetic saturation, iron loss, comprehensive grid library, physical multiport solver, IEC-certified PLC runtime or actual hardware communication. |
| Analysis | Millimeter-style graphs, physical 1mm A4 PDF, exact recorded sample hover, Bode semilog paper and crossovers, tracking metrics | Sample tolerances do not certify continuous compliance; margins from numeric grid and user-supplied transfer function. |
| Custom | Safe user-defined equations, conditional logic, states and sample time | No arbitrary native/Python plugins, subsystem hierarchy or full programming language. |
| ML | Editable demo blocks and trainable one-layer MLP and small random forest, binary classification/regression, holdout metrics, native inference | No arbitrary pretrained model import, multiclass, CNN/RNN, GPU training or industrial validation. |
| Community | Local SQLite, opt-in package install/export, optional HTTPS metadata refresh, matching package hash checks | Hosted community service, accounts, signed/reviewed packages and automatic contribution submission are future work. |
| Independence | Local standalone numerical simulator and offline symbolic mathematics | No original assistant API-backed tasks or YZED code in this project. |

## Next engineering milestones

1. Real-device WSL visual/interaction test and usability improvements.
2. Independent reference validation for each electrical and machine block, energy balance and parameter ranges.
3. Implicit stiff solvers, event localization, deterministic multi-rate semantics, DAE/physical circuit compilation and subsystem support.
4. Richer PLC and power electronics libraries with independently validated models.
5. Engineering uncertainty propagation, sweeps, sensitivity, Monte Carlo and reproducible model versioning.
6. Reviewed community repository, signed releases, version/dependency resolution, maintainer moderation and tests with contributions.

The project is not safety certified. Use validated engineering tools and professional review for real equipment, plant protection and high-consequence decisions.
