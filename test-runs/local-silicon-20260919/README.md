# Local silicon SCF smoke test

Ran `basic.in` with `pw.x` in the local Quantum Mobile Docker container on 2026-09-19. The input uses the course example settings: PBE, 50 Ry wavefunction cutoff, 200 Ry density cutoff, and a 7×7×7 k-point grid. The run converged in 5 iterations, finished with `JOB DONE.`, and reported a final total energy of -93.45255564 Ry.

Docker could not mount the existing `~/Desktop/qm-docker/work` path because macOS resolves it under `/Volumes/MAC_2`, which Docker Desktop could not access. For this isolated test, the compose file and shared work folder were placed under `/private/tmp/qm-docker-local`; the test container is named `quantum-mobile-local` so the existing `quantum-mobile` container is left untouched.

The Si pseudopotential downloaded successfully from the QE pseudopotentials site. The COD CIF endpoint failed its TLS handshake inside this older container, so this smoke test used the saved silicon `basic.in` structure directly and did not test CIF conversion.
