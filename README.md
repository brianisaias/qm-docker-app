# Quantum ESPRESSO Controller

Python desktop controls for local Quantum Mobile Docker and a school SSH server.

## What changed in v0.2.0

- **Choose Docker Compose File** identifies the selected Compose file and filters for both `.yml` and `.yaml`. The existing saved-path behavior is preserved; the app does not bundle your Compose file or scientific data.
- School login connects directly through SSH. Wi-Fi and VPN verification, automatic network checks, and the network-check button have been removed; network detection no longer disables the login fields or Connect button.
- The Bronco password is held only in memory while connecting. The field clears when connection starts; the worker discards its copy after submitting it to SSH, or on failure, cancellation, or disconnection. **The app never permanently saves the Bronco password** in files, settings, logs, or credentials storage, and never passes it as a command argument. Authentication output after automatic password submission is withheld to prevent credential echo. SSH host-key verification remains enabled.
- Local Docker and school SSH sessions automatically report their real shell user and absolute folder, for example `Current user: max | Folder: /home/max/work`. This describes the connected terminal, not the host Mac/Windows user. The result stays visible across tabs and clears on disconnection.
- **Check current location** in the toolbar above the tabs refreshes the result after `cd` or a user switch. Use it at a shell prompt; paths containing spaces are supported. **Use local max account** also refreshes the actual location.
- Windows and macOS terminal backends remain supported. The testing window title is **Quantum ESPRESSO Controller v0.2.0**. `app_code/settings.py` holds the central Python `VERSION` constant; the root `VERSION` file contains `0.2.0`, with a regression test checking they agree.

## Run in PyCharm

1. Open this project and select a Python interpreter with tkinter support.
2. Run the app. If terminal packages are missing, first-time setup installs them into the current Python environment. Internet access is needed only for installation; setup shows errors and allows retry. You can also install manually with `python -m pip install -r requirements.txt`.
3. Run `main.py`.

For local use, open Docker Desktop and choose your own Compose YAML file. The service must be named `quantum-mobile`, with the user `max` and a work directory at `/home/max/work`. The Compose file and scientific data are not included in this repository.

For remote use, select School Server and enter your Bronco ID and password. You still need a network route to the school server, such as the campus network or school VPN. OpenSSH connects to `10.104.94.21` and handles normal host-key verification. For SSH keys or interactive multi-factor authentication, leave the password field blank and answer the normal terminal prompts instead. Automatic password authentication times out after 60 seconds; close the connection and retry if needed. The configured server address is in `app_code/settings.py`.

## Controls

The toolbar above the tabs stays visible on every tab: **Check current location**, **List current directory** (including hidden files in the connected terminal), and **Interrupt calculation**. Directory actions are enabled when connected and idle; interrupt remains available during a calculation.

- **Connection:** open a local or remote terminal, disconnect, or stop the local container.
- **Calculations:** start pw.x, run an existing input file, interrupt the foreground program, or check its location.
- **Files & User:** manage the local shared folder, open the school file browser, or use the local max account.

Disconnect interrupts the foreground terminal program and exits the shell; it does not stop the local container. Stop Docker shuts down the local container. File deletion is permanent and affects the shared host folder.

## Development

See [EDITING_GUIDE.md](EDITING_GUIDE.md) for the function-specific modules.

Run offline regression tests:

```text
python -m unittest discover -s automated_checks -v
```

The suite includes non-graphical connection, login, Compose selection, location, and version checks, plus Tk UI regression tests. UI tests skip with a reason if a subprocess cannot initialize a graphical Tk session. Platform command responses are simulated; these tests do not establish compatibility with every Docker setup or school-server login. Job-scheduler integration is not implemented.

## School server file browser

After connecting, open **Files & User → Open school files** (Command+O on macOS, Ctrl+O elsewhere). Switch tabs with Command+1/2/3 on macOS or Ctrl+1/2/3 elsewhere. The separate SFTP connection supports a password or SSH keys and uses the host key verified by the terminal connection. Passwords are released after login. File operations run in the background; the browser can stay open while a calculation runs. Close it to disconnect SFTP. Interactive MFA and SSH ProxyJump/config aliases are not supported by this file login.

- Navigate with the editable path bar, Go, Up, Home, and folder double-clicks. Dotfiles are hidden by default; turn on **Show hidden files** when you need them. **Use folder in terminal** changes the interactive shell's directory explicitly.
- Create folders and text files; rename or move by path; copy/cut/paste files and folders; copy a selected path to the system clipboard.
- Upload local files, download a selected server file, or download an HTTP/HTTPS URL through this computer to the server. Transfers preserve existing server names and stage data before publication. Folder copies report errors and may leave completed items if interrupted; transfers do not resume automatically.
- Edit UTF-8 text up to 4 MiB, with undo, cut/copy/paste, text insertion, and Ctrl/Cmd+S. Saves check for changed server content before atomic replacement. Keep a separate backup for valuable files; a simultaneous external write in the final save interval cannot be locked out by SFTP.
- Deletion asks for confirmation and recursively removes folder contents. It never follows symlinks. The editor and file transfers require regular files.
- The calculation controls are file-driven: download or upload the files you need, edit any text input, convert any selected CIF, and run any selected QE input into a named output file. There are no Si- or Al-specific buttons. The course walkthrough remains in [the project documentation](examples/README.md), outside the reusable server controls.

SFTP uses [Paramiko](https://docs.paramiko.org/en/stable/api/sftp.html), and URL downloads use the operating-system TLS trust store when available; both are installed by first-time setup. Atomic editor saves require the OpenSSH POSIX rename extension; unsupported servers report an error and retain the original file. The file operations have offline filesystem and UI tests; school-server availability, authentication, and installed scientific tools still depend on the selected server.
