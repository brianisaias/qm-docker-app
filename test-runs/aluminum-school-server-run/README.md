# Aluminum QE test run

Both runs completed on the school server in `~/Al_test_20260919`, through the Quantum ESPRESSO app’s connected terminal. The original files in your Senior Project folder were not changed.

`cif2cell` converted an FCC Al CIF based on your supplied CIF’s `Fm-3m` symmetry and 4.03892969 Å cubic cell. It reported that site occupancy was omitted and assumed full occupancy. The resulting primitive fcc cell has one Al atom. The server had `pw.x` and `cif2cell`; `sbatch` and `qsub` were not available, so the runs used the direct serial `pw.x` command shown in the Quantum Mobile instructions.

The Al pseudopotential was fetched into the run folder. Its SHA-256 matches your local `Al.pbe-n-kjpaw_psl.1.0.0.UPF`: `450c947cbbf30c33a5a77685bbe9a270947816f8a93837c02c749d0ee4e3ab4a`. The local `example Al.upf.txt` has the same XML data; it is a text rendering of the UPF, not a QE output.

| Run | Mesh | Exit | SCF convergence | QE total energy |
|---|---:|---:|---|---:|
| Smoke test | 2×2×2 | 0 | Achieved | −39.55249867 Ry |
| Course settings | 7×7×7 | 0 | Achieved | −39.5061351 Ry |

Both outputs contained `JOB DONE.`. The energies differ because the k-point grids differ; neither is a convergence study. Inputs are kept here. Raw output and scratch files remain on the server and have not been downloaded.
