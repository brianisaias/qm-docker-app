# Quantum ESPRESSO Controller

A Python desktop application for managing computational materials simulations through local Docker containers and remote Linux environments.

**Stack:** Python · Tkinter · Docker Compose · SSH/SFTP · Quantum ESPRESSO

## Desktop interface

![Connection workspace](docs/images/gui-connection.png)

![Calculation workspace](docs/images/gui-calculations.png)

[Files and user workspace](docs/images/gui-files.png)

## Features

- Manage local and remote terminal sessions.
- Prepare calculation folders and inspect input files and pseudopotentials.
- Run Quantum ESPRESSO calculations and check output logs.
- Browse, transfer and edit files; convert CIF structures to simulation inputs.

```mermaid
flowchart LR
  UI[Desktop GUI] --> D[Local Docker]
  UI --> S[Remote SSH]
  D --> Q[Quantum ESPRESSO]
  S --> Q
  Q --> O[Calculation output]
```

## Example SCF test runs

| Material | k-point mesh | Total energy (Ry) |
| --- | --- | ---: |
| [Silicon](test-runs/local-silicon-20260919/) | 7 × 7 × 7 | −93.45255564 |
| [Aluminum](test-runs/aluminum-school-server-run/) | 2 × 2 × 2 | −39.55249867 |
| [Aluminum](test-runs/aluminum-school-server-run/) | 7 × 7 × 7 | −39.5061351 |

## Get started

```bash
python -m pip install -r requirements.txt
python main.py
```

Use Docker Desktop for local mode or an authorized remote connection. Designed for Windows and macOS.

[Example workflow](examples/README.md) · [Source code](app_code/) · [Tests](automated_checks/) · [Development guide](EDITING_GUIDE.md)
