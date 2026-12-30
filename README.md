# Quantum ESPRESSO Controller

**Python desktop application for managing computational materials simulations on a local Docker container or an authorized remote Linux server.**

This application brings connection management, calculation execution, file management and terminal output into one graphical workspace. It is a controller for Quantum ESPRESSO, not a replacement for its density functional theory (DFT) solver.

**Stack:** Python · Tkinter · Docker Compose · SSH/SFTP · Quantum ESPRESSO

**Version:** 0.4.0 (testing; see [VERSION](VERSION)).

## How it works

```mermaid
flowchart LR
  UI[Desktop GUI] --> D[Local Docker]
  UI --> S[Remote SSH / SFTP]
  D --> Q[Quantum ESPRESSO pw.x]
  S --> Q
  Q --> O[Output log and energy check]
  O --> UI
```

*Architecture diagram based on the source code; not a screenshot.*

| Workspace | What it does |
| --- | --- |
| Connection | Starts or connects to Quantum Mobile locally, or opens an authorized school-server session. |
| Calculations | Checks the solver, prepares a working folder, reviews input/pseudopotential files, runs pw.x and checks the output. |
| Files & User | Manages shared local files and remote files; remote browser code supports SFTP transfers, text editing and CIF conversion using cif2cell. |
| Terminal & status | Displays session output, current user/folder and calculation activity. |

## Recorded demonstration results

| Test | k-point mesh | Final total energy | Completion |
| --- | --- | ---: | --- |
| [Local silicon SCF](test-runs/local-silicon-20260919/) | 7 × 7 × 7 | −93.45255564 Ry | 5 iterations; JOB DONE |
| [Remote aluminum smoke test](test-runs/aluminum-school-server-run/) | 2 × 2 × 2 | −39.55249867 Ry | SCF converged |
| [Remote aluminum course settings](test-runs/aluminum-school-server-run/) | 7 × 7 × 7 | −39.5061351 Ry | SCF converged |

These are repository-recorded smoke tests, not a convergence study or independently reproduced benchmark. The [silicon raw output](test-runs/local-silicon-20260919/basic.out) is included; the aluminum raw outputs remain on the server according to its test notes.

## Interface preview

An authentic screenshot of the desktop application has not yet been committed. Useful future screenshots: the connection view with personal details hidden, calculation controls with a completed output, and the remote file browser.

## Getting started

1. Use a Python environment with Tkinter and install dependencies:
   `python -m pip install -r requirements.txt`
2. Run `python main.py` (or open main.py in PyCharm).
3. For local calculations, start Docker Desktop and select the included [Compose file](compose.yaml) or a compatible user-provided configuration.
4. For remote calculations, use an authorized network and account. Keep credentials private and retain SSH host-key verification.
5. Follow the [example calculation workflow](examples/README.md).

The local service uses Quantum Mobile, user max, and a shared work directory at /home/max/work. The application is designed for Windows and macOS. Remote access is institution-specific.

## Project layout

- [app_code/](app_code/): GUI, connection, calculation, file and terminal modules.
- [automated_checks/](automated_checks/): regression tests.
- [examples/](examples/): sample input and instructions.
- [test-runs/](test-runs/): recorded calculation demonstrations.
- [EDITING_GUIDE.md](EDITING_GUIDE.md): development guide.

Run tests with `python -m unittest discover -s automated_checks -v`. Tests were not rerun during this documentation update. Scheduler integration is not implemented. File deletions can affect the shared host folder; use care.

## Earlier release notes

The earlier v0.2.0 documentation is retained in [docs/release-notes-v0.2.0.md](docs/release-notes-v0.2.0.md) for historical reference.
