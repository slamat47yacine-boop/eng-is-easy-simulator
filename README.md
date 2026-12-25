# ENG is easy

![ENG is easy logo](studio/assets/logo.png)

Independent local electrical engineering, automation and machine learning simulation workstation.

## Features

- 96 built-in causal signal-flow blocks: sources, electrical circuits, machines, power electronics, automation, control, isolation and protection models.
- Native C++20 simulation engine: fixed Euler and RK4, adaptive RK45, continuous and sampled states, integration step and output interval, relative and absolute solver tolerance.
- Visual block editor with schematic-style symbols, wiring, movable panels, parameter inspector, save/load and undo/redo.
- Custom equations, conditional logic and user blocks.
- Train exportable neural networks and random forests from local CSV.
- Millimeter-paper graphs, actual-size A4 chart PDF, Bode semilog analysis, hover coordinates and tracking metrics.
- Local community block exchange with user approval and optional HTTPS catalog refresh.
- Offline symbolic mathematics and engineering design-review prompts.

## Run on Linux or WSLg

A graphical Linux environment, Python with Tkinter and a C++20 compiler are needed.

```bash
git clone https://github.com/slamat47yacine-boop/eng-is-easy-simulator.git
cd eng-is-easy-simulator
./setup_studio.sh --ml
./run_studio.sh
```

On Debian/Kali, system prerequisites may be installed using the distribution's package manager if they are missing. The setup script creates its own .studio-venv and compiles the native engine. No API key or connection to an external AI service is required for simulation.

## Examples and tests

Choose an example in the Simulation tab, validate, set time and numerical parameters, and run. The protected motor example demonstrates simulated phase loss, a sampled relay, and a contactor command. These simplified educational models do not certify real equipment safety.

```bash
.studio-venv/bin/python -m unittest discover -s tests/studio -v
.studio-venv/bin/python -m studio.cli examples/studio/rc_step.json --output rc.csv
```

See [engineering models and limitations](docs/engineering.md), [user guide](docs/user-guide.md) and [feature status](docs/feature-status.md).

## Status and license

Version 2.1 alpha. Educational simulation and engineering prototyping; not certified for industrial safety, physical-circuit design or equipment protection. This repository is independent of the developer's original engineering assistant and YZED language projects. A software license has not yet been selected.
