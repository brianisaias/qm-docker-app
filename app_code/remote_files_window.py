"""Responsive school-server browser and text editor with SFTP transfers."""
import posixpath as pp
import queue
import shlex
import stat
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk, simpledialog, filedialog, messagebox
from urllib.parse import urlsplit, unquote
from .remote_files import RemoteFiles, child_path
from .settings import SERVER

def qe_command(folder, filename, output):
    child_path(folder, filename)
    child_path(folder, output)
    return ('cd ' + shlex.quote(folder) + ' && (set -C; pw.x -input '
            + shlex.quote('./' + filename) + ' > ' + shlex.quote('./' + output) + ' 2>&1)')


def visible_remote_entries(entries, show_hidden=False):
    return [item for item in entries if show_hidden or not item.filename.startswith('.')]


class RemoteFilesWindow(tk.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.username = parent.bronco_id.get().strip()
        self.title('School server files — ' + self.username)
        self.geometry('1050x680')
        self.minsize(1050, 550)
        self.backend = None
        self.folder = '.'
        self.entries = {}
        self.file_clipboard = None
        self.busy = False
        self.editors = []
        self.results = queue.Queue()
        self.actions = []
        self.remote_entries = []
        self.show_hidden = tk.BooleanVar(value=False)
        panel = ttk.Frame(self, padding=12)
        panel.pack(fill='both', expand=True)
        self.notice = tk.StringVar(value='Connect to browse school-server files.')
        self.path = tk.StringVar(value='~')
        row = ttk.Frame(panel)
        row.pack(fill='x')
        ttk.Label(row, text='Server folder:').pack(side='left')
        entry = ttk.Entry(row, textvariable=self.path)
        entry.pack(side='left', fill='x', expand=True, padx=6)
        entry.bind('<Return>', lambda _: self.guard(self.go))
        self.add_button(row, 'Go', self.go)
        self.add_button(row, 'Up', lambda: self.navigate(pp.dirname(self.folder)))
        self.add_button(row, 'Home', lambda: self.navigate('~'))
        self.add_button(row, 'Refresh', self.refresh)
        groups = [
            [('New folder', self.new_folder), ('New file', self.new_file), ('Edit / Open', self.open_item),
             ('Rename / Move', self.rename), ('Delete', self.delete), ('Copy', lambda: self.copy(False)),
             ('Cut', lambda: self.copy(True)), ('Paste', self.paste)],
            [('Upload files', self.upload), ('Download file', self.download), ('Download URL to server', self.fetch_url),
             ('Copy path', self.copy_path), ('Use folder in terminal', self.use_folder)],
            [('Convert selected CIF', self.convert_cif), ('Run selected input', self.run_input)],
        ]
        for group in groups:
            row = ttk.Frame(panel)
            row.pack(fill='x', pady=(8, 0))
            for label, callback in group:
                self.add_button(row, label, callback)
        options = ttk.Frame(panel)
        options.pack(fill='x', pady=10)
        ttk.Label(options, text='Double-click folders to navigate or text files to edit.').pack(side='left', anchor='w')
        ttk.Checkbutton(options, text='Show hidden files', variable=self.show_hidden,
                        command=self.render_listing).pack(side='right')
        table = ttk.Frame(panel)
        table.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(table, columns=('kind', 'size'), selectmode='browse')
        for key, label, width in [('#0', 'Name', 570), ('kind', 'Type', 100), ('size', 'Bytes', 120)]:
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width)
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll.pack(side='right', fill='y')
        self.tree.bind('<Double-1>', lambda _: self.guard(self.open_item))
        for prefix in ('Control', 'Command'):
            for key, callback in [('c', lambda: self.copy(False)), ('x', lambda: self.copy(True)), ('v', self.paste)]:
                self.tree.bind(f'<{prefix}-{key}>', lambda event, fn=callback: self.shortcut(fn))
        ttk.Label(panel, textvariable=self.notice, wraplength=990).pack(anchor='w', pady=8)
        self.connect_button = ttk.Button(panel, text='Connect / Retry file login', command=self.login)
        self.connect_button.pack(anchor='e')
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_id = self.after(100, self.poll)
        self.after_idle(self.login)

    def add_button(self, row, label, callback):
        button = ttk.Button(row, text=label, command=lambda: self.guard(callback))
        button.pack(side='left', padx=(0, 4))
        self.actions.append(button)

    def shortcut(self, callback):
        self.guard(callback)
        return 'break'

    def guard(self, callback):
        if self.busy or self.backend is None:
            return
        try:
            callback()
        except Exception as error:
            messagebox.showerror('School files', str(error), parent=self)

    def submit(self, label, operation, done=None):
        if self.busy:
            raise RuntimeError('Wait for the current file operation to finish.')
        self.busy = True
        self.notice.set(label)
        for button in self.actions:
            button.configure(state='disabled')
        self.connect_button.configure(state='disabled')
        def work():
            try:
                self.results.put((True, operation(), done))
            except Exception as error:
                self.results.put((False, str(error), None))
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            ok, value, done = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.busy = False
            for button in self.actions:
                button.configure(state='normal' if self.backend else 'disabled')
            self.connect_button.configure(state='disabled' if self.backend else 'normal')
            if ok:
                self.notice.set('Done.')
                if done:
                    try:
                        done(value)
                    except Exception as error:
                        messagebox.showerror('School files', str(error), parent=self)
            else:
                self.notice.set('Operation failed. ' + value)
                messagebox.showerror('School files', value, parent=self)
        self.poll_id = self.after(100, self.poll)

    def login(self):
        if self.busy or self.backend:
            return
        password = simpledialog.askstring('School file login',
            f'{self.username}@{SERVER}\nEnter your school password for file transfers, or leave blank for SSH keys.\nFirst connect in the main terminal to verify the server host key.', show='*', parent=self)
        if password is None:
            return
        # The one-shot worker releases its password reference after authentication.
        credentials = [password]
        password = None
        def connect():
            try:
                return RemoteFiles.connect(SERVER, self.username, credentials[0])
            finally:
                credentials.clear()
        def ready(backend):
            self.backend = backend
            self.connect_button.configure(state='disabled')
            self.navigate('~')
        self.submit('Connecting to school files…', connect, ready)

    def go(self):
        self.navigate(self.path.get())

    def navigate(self, path):
        folder = self.folder
        self.submit('Loading folder…', lambda: self.backend.listing(folder, path), self.show_listing)

    def refresh(self, _=None):
        self.navigate(self.folder)

    def show_listing(self, listing):
        self.folder, entries = listing
        self.path.set(self.folder)
        self.remote_entries = entries
        self.render_listing()

    def render_listing(self):
        self.tree.delete(*self.tree.get_children())
        self.entries.clear()
        visible = visible_remote_entries(self.remote_entries, self.show_hidden.get())
        for item in visible:
            kind = 'Folder' if stat.S_ISDIR(item.st_mode) else 'Link' if stat.S_ISLNK(item.st_mode) else 'File'
            key = self.tree.insert('', 'end', text=item.filename, values=(kind, item.st_size))
            self.entries[key] = item
        hidden_count = len(self.remote_entries) - len(visible)
        suffix = f' ({hidden_count} hidden)' if hidden_count else ''
        self.notice.set(f'{len(visible)} items in {self.folder}{suffix}')

    def selected(self):
        keys = self.tree.selection()
        if not keys:
            raise ValueError('Select a file or folder first.')
        item = self.entries[keys[0]]
        return child_path(self.folder, item.filename), item

    def name(self, title, initial=''):
        name = simpledialog.askstring(title, 'File or folder name:', initialvalue=initial, parent=self)
        return None if name is None else child_path(self.folder, name)

    def new_folder(self):
        path = self.name('New folder')
        if path:
            self.submit('Creating folder…', lambda: self.backend.sftp.mkdir(path), self.refresh)

    def new_file(self):
        path = self.name('New text file', 'calculation.in')
        if path:
            self.submit('Creating file…', lambda: self.backend.save_text(path, ''), lambda _: self.edit(path))

    def open_item(self):
        path, item = self.selected()
        if stat.S_ISDIR(item.st_mode) or stat.S_ISLNK(item.st_mode):
            # Folder links can be browsed; regular-file checks still protect editor/transfers.
            self.navigate(path)
        else:
            self.edit(path)

    def edit(self, path):
        self.submit('Reading text file…', lambda: self.backend.read_text(path),
                    lambda data: self.editors.append(RemoteEditor(self, path, *data)))

    def rename(self):
        source, item = self.selected()
        value = simpledialog.askstring('Rename / Move', 'New name or destination path (relative to this folder, or absolute):', initialvalue=item.filename, parent=self)
        if value is not None:
            if not value or any(c in value for c in '\x00\r\n'):
                raise ValueError('Enter a valid destination path.')
            destination = pp.normpath(pp.join(self.folder, value))
            self.submit('Moving item…', lambda: self.backend.rename(source, destination), self.refresh)

    def delete(self):
        path, item = self.selected()
        if messagebox.askyesno('Delete permanently?', f'Delete {path}?\n\nFolders include ALL their contents. This cannot be undone.', parent=self):
            self.submit('Deleting item…', lambda: self.backend.delete(path), self.refresh)

    def copy(self, cut):
        source, item = self.selected()
        self.file_clipboard = (source, cut)
        self.notice.set(('Cut' if cut else 'Copied') + ' ' + item.filename + '. Navigate to a folder and choose Paste.')

    def paste(self):
        if not self.file_clipboard:
            raise ValueError('Copy or cut a server item first.')
        source, cut = self.file_clipboard
        destination = self.name('Paste as', pp.basename(source))
        if destination:
            def complete(_):
                if cut:
                    self.file_clipboard = None
                self.refresh()
            self.submit('Moving…' if cut else 'Copying…',
                        lambda: (self.backend.rename if cut else self.backend.copy)(source, destination), complete)

    def copy_path(self):
        path, _ = self.selected()
        self.clipboard_clear()
        self.clipboard_append(path)
        self.notice.set('Path copied: ' + path)

    def upload(self):
        sources = filedialog.askopenfilenames(parent=self, title='Upload files to school server')
        folder = self.folder
        if sources:
            def transfer():
                for source in sources:
                    self.backend.upload(source, child_path(folder, Path(source).name))
            self.submit('Uploading files… Existing names are preserved.', transfer, self.refresh)

    def download(self):
        source, item = self.selected()
        destination = filedialog.asksaveasfilename(parent=self, title='Download to this computer', initialfile=item.filename)
        if destination:
            self.submit('Downloading file…', lambda: self.backend.download(source, destination),
                        lambda _: self.notice.set('Downloaded to ' + destination))

    def fetch_url(self):
        url = simpledialog.askstring('Download URL to server', 'HTTP or HTTPS file URL (downloaded through this computer):', parent=self)
        if not url:
            return
        destination = self.name('Save download as', unquote(pp.basename(urlsplit(url).path)))
        if destination:
            self.submit('Downloading URL to server…', lambda: self.backend.fetch_url(url, destination), self.refresh)

    def terminal_ready(self):
        app = self.parent
        if (not app.connected or app.method.get() != 'remote' or app.calculating or app.disconnecting
                or app.bronco_id.get().strip() != self.username):
            raise ValueError('Connect the main terminal to this school account and wait for any calculation to finish.')
        return app

    def use_folder(self):
        app = self.terminal_ready()
        app.send_command('cd ' + shlex.quote(self.folder))
        app.check_current_location()
        self.notice.set('Directory change sent to terminal; check its location status.')

    def run_input(self):
        path, item = self.selected()
        if not stat.S_ISREG(item.st_mode):
            raise ValueError('Select a QE input file.')
        app = self.terminal_ready()
        output = simpledialog.askstring('Run Quantum ESPRESSO', 'Output filename (must not already exist):',
                                       initialvalue=pp.splitext(item.filename)[0] + '.out', parent=self)
        if output:
            app.start_qe_command(qe_command(self.folder, item.filename, output))
            self.notice.set('Calculation started in the terminal. Refresh to see the output file, then open or download it.')

    def convert_cif(self):
        path, item = self.selected()
        if not stat.S_ISREG(item.st_mode) or not item.filename.lower().endswith('.cif'):
            raise ValueError('Select the downloaded .cif file first.')
        app = self.terminal_ready()
        output = simpledialog.askstring('Convert CIF', 'New QE input filename:', initialvalue='converted.in', parent=self)
        if output:
            child_path(self.folder, output)
            # Convert into a unique directory so cif2cell cannot overwrite existing work.
            script = ('cd ' + shlex.quote(self.folder) + ' && tmp=$(mktemp -d .qm-cif-XXXXXX) && '
                      'cif2cell ' + shlex.quote('./' + item.filename) + ' -p quantum-espresso -o "$tmp/result.in" && '
                      'ln "$tmp/result.in" ' + shlex.quote('./' + output) + ' && rm "$tmp/result.in" && rmdir "$tmp"')
            app.start_qe_command(script)
            self.notice.set('Conversion sent to the terminal. Refresh when finished, then edit the new input file.')

    def close(self):
        if self.busy:
            self.notice.set('Wait for the current file operation to finish before closing.')
            return
        for editor in list(self.editors):
            if editor.winfo_exists() and not editor.close():
                return
        self.after_cancel(self.poll_id)
        if self.backend:
            self.backend.close()
        self.destroy()


class RemoteEditor(tk.Toplevel):
    def __init__(self, browser, path, text, digest):
        super().__init__(browser)
        self.browser, self.path, self.digest = browser, path, digest
        self.title('Edit server file — ' + path)
        self.geometry('900x650')
        self.saved_text = text
        row = ttk.Frame(self, padding=8)
        row.pack(fill='x')
        self.save_button = ttk.Button(row, text='Save to server', command=self.save)
        self.save_button.pack(side='left')
        for label, event in [('Undo', '<<Undo>>'), ('Cut', '<<Cut>>'), ('Copy', '<<Copy>>'), ('Paste', '<<Paste>>')]:
            ttk.Button(row, text=label, command=lambda e=event: self.text.event_generate(e)).pack(side='left', padx=3)
        ttk.Button(row, text='Insert text file', command=self.insert_file).pack(side='left', padx=3)
        ttk.Button(row, text='Select all', command=lambda: self.text.tag_add('sel', '1.0', 'end-1c')).pack(side='left')
        self.status = tk.StringVar(value=path)
        ttk.Label(self, textvariable=self.status, wraplength=860).pack(anchor='w', padx=8)
        frame = ttk.Frame(self)
        frame.pack(fill='both', expand=True, padx=8, pady=8)
        self.text = tk.Text(frame, undo=True, wrap='none', font=('Courier', 12))
        vertical = ttk.Scrollbar(frame, command=self.text.yview)
        horizontal = ttk.Scrollbar(frame, orient='horizontal', command=self.text.xview)
        self.text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.text.grid(row=0, column=0, sticky='nsew')
        vertical.grid(row=0, column=1, sticky='ns')
        horizontal.grid(row=1, column=0, sticky='ew')
        self.text.insert('1.0', text)
        self.text.edit_reset()
        for prefix in ('Control', 'Command'):
            self.bind(f'<{prefix}-s>', lambda _: self.save())
        self.protocol('WM_DELETE_WINDOW', self.close)

    def insert_file(self):
        path = filedialog.askopenfilename(parent=self, title='Insert local text at cursor')
        if path:
            try:
                from .remote_files import TEXT_LIMIT
                with open(path, 'rb') as source:
                    data = source.read(TEXT_LIMIT + 1)
                if len(data) > TEXT_LIMIT or b'\0' in data:
                    raise ValueError('Choose a text file up to 4 MiB.')
                self.text.insert('insert', data.decode('utf-8'))
            except Exception as error:
                messagebox.showerror('Insert text', str(error), parent=self)

    def save(self):
        if self.browser.busy:
            self.status.set('Wait for the current file operation, then Save again.')
            return 'break'
        text = self.text.get('1.0', 'end-1c')
        def done(digest):
            self.digest, self.saved_text = digest, text
            self.status.set('Saved to server: ' + self.path)
        self.browser.submit('Saving ' + self.path + '…',
                            lambda: self.browser.backend.save_text(self.path, text, self.digest), done)
        return 'break'

    def close(self):
        if self.browser.busy:
            self.status.set('Wait for the current file operation before closing.')
            return False
        if self.text.get('1.0', 'end-1c') != self.saved_text:
            if not messagebox.askyesno('Discard unsaved edits?', 'Close this editor and discard your unsaved changes?', parent=self):
                return False
        self.browser.editors.remove(self)
        self.destroy()
        return True
