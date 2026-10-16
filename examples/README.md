# Basic calculation workflow

`basic.in` is a silicon course example for **1 Basic calculation with Quantum Espresso.docx**. It uses the document's 50/200 Ry cutoffs and 7×7×7 mesh. The server browser actions themselves work with arbitrary calculation files; this input is only sample data.

In the School Server file browser, create or enter a work folder, then use **Upload files** or **Download URL to server** for the CIF, pseudopotential, and other input data you need. **New folder**, **New file**, **Edit / Open**, **Rename / Move**, **Copy**, **Cut**, **Paste**, **Download file**, and **Copy path** operate on selected server items. Hidden dotfiles are off by default; turn on **Show hidden files** to inspect them.

For a CIF-based calculation, select the `.cif` file and choose **Convert selected CIF**. This needs `cif2cell` on the server and creates a new QE input without overwriting an existing one. Open that input, edit the control/system/electrons settings and pseudopotential name for the calculation, and save it. Select any QE input and choose **Run selected input**; choose a new output filename when prompted. This launches `pw.x` in the selected folder and protects existing output files.

When the run finishes, open or download the output and check for `JOB DONE.` and the `! total energy` line. The app's **Download URL to server**, **Convert selected CIF**, and **Run selected input** controls are generic; use them with your chosen species and files. They do not submit jobs to a scheduler.

The silicon reference inputs use these URLs:

- https://www.crystallography.net/cod/9008566.cif
- https://pseudopotentials.quantum-espresso.org/upf_files/Si.pbe-n-kjpaw_psl.1.0.0.UPF
