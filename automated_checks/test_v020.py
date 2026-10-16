"""Offline checks without a graphical session or real credentials."""
import queue
import os
import shlex
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import pyte
from app_code.connection_manager import ConnectionControls
from app_code.terminal_display import TerminalDisplay
from app_code.status_events import StatusEvents
from app_code.interface_layout import InterfaceLayout
from app_code.ssh_login import LoginSecret
from app_code.docker_controls import LocalControls
from app_code.settings import VERSION


class Value:
    def __init__(self, value=''):
        self.value = value
    def get(self):
        return self.value
    def set(self, value):
        self.value = value


class Harness(ConnectionControls, TerminalDisplay, StatusEvents, InterfaceLayout):
    def __init__(self):
        for name in ('activity', 'user_status', 'connection_status', 'job_status', 'password', 'bronco_id', 'compose_path', 'docker_status'):
            setattr(self, name, Value())
        self.method = Value('remote')
        self.active = self.connected = self.calculating = self.disconnecting = self.docker_busy = self.closing = False
        self.login_secret = None
        self.received = self.location_marker = self.job_marker = ''
        self.ready_marker = 'QM_READY_TEST'
        self.max_marker = 'QM_MAX_TEST'
        self.events = queue.Queue()
        self.write_lock = threading.Lock()
        self.terminal = Mock()
        self.screen = pyte.Screen(100, 24)
        self.stream = pyte.Stream(self.screen)
        self.buttons = {name: Mock() for name in ('Connect', 'Disconnect', 'Check QE', 'Show Files', 'Run Calculation', 'Run pw.x', 'Stop Calculation', 'Check current location', 'List current directory')}
        for name in ('local_radio', 'remote_radio', 'choose_button', 'id_entry', 'password_entry', 'docker_badge', 'stop_docker_button', 'max_button'):
            setattr(self, name, Mock())
        self.after = Mock()
        self.render_terminal = Mock()


class SchoolConnectionTests(unittest.TestCase):
    def test_school_login_available_without_network_detection(self):
        app = Harness()
        app.update_controls()
        app.id_entry.configure.assert_called_with(state='normal')
        app.password_entry.configure.assert_called_with(state='normal')
        self.assertIn(unittest.mock.call(state='normal'), app.buttons['Connect'].configure.call_args_list)
        app.bronco_id.set('student')
        with patch('app_code.connection_manager.threading.Thread') as thread:
            app.connect()
        thread.return_value.start.assert_called_once()
        self.assertEqual(thread.call_args.kwargs['args'][0], 'remote')
        self.assertTrue(app.active)


class PasswordTests(unittest.TestCase):
    def test_host_key_prompt_preserved_and_password_sent_once(self):
        secret = LoginSecret('synthetic-secret')
        terminal = Mock()
        host_key = 'Are you sure you want to continue connecting (yes/no/[fingerprint])? '
        self.assertEqual(secret.process(host_key, terminal, 'READY'), host_key)
        terminal.write.assert_not_called()
        secret.process('\r\nstudent@server pass', terminal, 'READY')
        output = secret.process('word: ', terminal, 'READY')
        terminal.write.assert_called_once_with('synthetic-secret\r')
        self.assertNotIn('synthetic-secret', output)
        self.assertEqual(secret.password, '')
        self.assertEqual(secret.process('synthetic-', terminal, 'READY'), '')
        self.assertEqual(secret.process('secret\r\nRE', terminal, 'READY'), '')
        self.assertEqual(secret.process('ADY\r\n$ ', terminal, 'READY'), '\r\nREADY\r\n$ ')
        self.assertEqual(secret.prompt, '')

    def test_failure_and_cancel_clear_secret(self):
        secret = LoginSecret('synthetic-secret')
        secret.process('Password: ', Mock(), 'READY')
        with self.assertRaises(RuntimeError):
            secret.process('Permission denied', Mock(), 'READY')
        self.assertEqual(secret.password, '')
        self.assertEqual(secret.prompt, '')
        app = Harness()
        app.active = True
        app.password.set('synthetic-secret')
        app.login_secret = LoginSecret('synthetic-secret')
        with patch('app_code.connection_manager.threading.Thread'):
            app.disconnect()
        self.assertEqual(app.password.get(), '')
        self.assertEqual(app.login_secret.password, '')

    def test_connect_moves_password_to_memory_only(self):
        app = Harness()
        app.bronco_id.set('student')
        app.password.set('synthetic-secret')
        with patch('app_code.connection_manager.threading.Thread'), patch.object(Path, 'write_text') as write:
            app.connect()
            write.assert_not_called()
        self.assertEqual(app.password.get(), '')
        self.assertEqual(app.login_secret.password, 'synthetic-secret')
        self.assertNotIn('synthetic-secret', app.activity.get())
        self.assertNotIn('synthetic-secret', repr(list(app.events.queue)))
        app.events.put(('closed', ''))
        app.poll_events()
        self.assertIsNone(app.login_secret)

    def test_local_connection_failure_is_not_replaced_by_generic_close_message(self):
        app = Harness()
        app.active = True
        app.events.put(('error', 'Docker Desktop did not become ready.'))
        app.events.put(('closed', ''))
        app.poll_events()
        self.assertEqual(app.activity.get(), 'Docker Desktop did not become ready.')

    def test_worker_failure_clears_password_and_hides_exception(self):
        app = Harness()
        app.login_secret = LoginSecret('synthetic-secret')
        with patch('app_code.connection_manager.find_program', side_effect=RuntimeError('synthetic-secret')):
            app.connection_worker('remote', '', 'student', app.ready_marker)
        self.assertIsNone(app.login_secret)
        self.assertNotIn('synthetic-secret', repr(list(app.events.queue)))

    def test_worker_authentication_events_never_contain_password(self):
        app = Harness()
        app.cancel_connection = False
        app.login_secret = LoginSecret('synthetic-secret')
        terminal = Mock()
        terminal.read.side_effect = ["student@server password: ", "synthetic-", "secret\r\n" + app.ready_marker + "\r\n$ ", EOFError()]
        terminal.alive.return_value = False
        with patch('app_code.connection_manager.find_program', return_value='ssh'), patch('app_code.connection_manager.TerminalProcess', return_value=terminal) as spawn, patch.object(Path, 'write_text') as write:
            app.connection_worker('remote', '', 'student', app.ready_marker)
        terminal.write.assert_called_once_with('synthetic-secret\r')
        self.assertIsNone(app.login_secret)
        self.assertNotIn('synthetic-secret', repr(list(app.events.queue)))
        self.assertNotIn('synthetic-secret', repr(spawn.call_args))
        self.assertNotIn('StrictHostKeyChecking=no', repr(spawn.call_args))
        write.assert_not_called()



class LocationTests(unittest.TestCase):
    def setUp(self):
        self.app = Harness()
        self.app.active = self.app.connected = True

    def frame(self, user, folder):
        return f'\r\n{self.app.location_marker}:{(user + chr(10)).encode().hex()}:{(folder + chr(10)).encode().hex()}:END\r\n'

    def test_auto_check_local_and_school(self):
        for method in ('local', 'remote'):
            self.app.connected = False
            self.app.received = ''
            self.app.method.set(method)
            self.app.process_output('\r\nQM_READY_TEST\r\n')
            self.assertTrue(self.app.connected)
            self.assertTrue(self.app.location_marker)
            self.assertIn('pwd -P', self.app.terminal.write.call_args.args[0])

    def test_split_response_spaces_unicode_refresh_and_stale_reply(self):
        self.app.check_current_location()
        old = self.frame('max', '/home/max/work')
        self.app.check_current_location()
        self.app.process_output(old)
        self.assertEqual(self.app.user_status.get(), 'Current user: checking…')
        frame = self.frame('student', '/home/student/my work/é')
        for char in frame:
            self.app.process_output(char)
        self.assertEqual(self.app.user_status.get(), 'Current user: student | Folder: /home/student/my work/é')
        self.app.check_current_location()
        self.app.process_output(self.frame('root', '/tmp/new folder'))
        self.assertEqual(self.app.user_status.get(), 'Current user: root | Folder: /tmp/new folder')

    def test_echo_does_not_parse_and_closed_clears(self):
        self.app.check_current_location()
        self.app.process_output(self.app.terminal.write.call_args.args[0])
        self.assertEqual(self.app.user_status.get(), 'Current user: checking…')
        self.app.process_output(self.frame('max', '/home/max/work'))
        self.app.events.put(('closed', ''))
        self.app.poll_events()
        self.assertEqual(self.app.user_status.get(), 'Terminal user: not connected')
        self.assertEqual(self.app.location_marker, '')

    @unittest.skipIf(os.name == "nt", "POSIX shell integration check runs on macOS")
    def test_actual_shell_cd_refresh(self):
        with tempfile.TemporaryDirectory(prefix='qm work ') as folder:
            self.app.check_current_location()
            command = self.app.terminal.write.call_args.args[0].strip()
            result = subprocess.run(['/bin/sh', '-c', command], cwd=folder, capture_output=True, text=True, check=True)
            self.app.process_output(result.stdout)
            user = subprocess.check_output(['id', '-un'], text=True).strip()
            self.assertEqual(self.app.user_status.get(), f'Current user: {user} | Folder: {Path(folder).resolve()}')

    @unittest.skipIf(os.name == "nt", "POSIX shell integration check runs on macOS")
    def test_refresh_after_cd_in_same_shell(self):
        with tempfile.TemporaryDirectory(prefix='qm work ') as folder:
            self.app.check_current_location()
            first_command = self.app.terminal.write.call_args.args[0].strip()
            self.app.check_current_location()
            second_command = self.app.terminal.write.call_args.args[0].strip()
            script = first_command + "\ncd " + shlex.quote(folder) + "\n" + second_command
            result = subprocess.run(['/bin/sh'], input=script, capture_output=True, text=True, check=True)
            self.app.process_output(result.stdout)
            self.assertTrue(self.app.user_status.get().endswith('Folder: ' + str(Path(folder).resolve())))

    def test_conpty_rendered_response_wrapping(self):
        self.app.check_current_location()
        frame = self.frame('max', '/home/max/a folder with spaces').strip()
        # ConPTY can replace newlines with cursor-addressing sequences.
        self.app.process_output('\x1b[2;1H' + frame[:70] + '\x1b[3;1H' + frame[70:])
        self.assertEqual(self.app.user_status.get(), 'Current user: max | Folder: /home/max/a folder with spaces')

    def test_list_current_directory_uses_active_terminal(self):
        for method in ('local', 'remote'):
            self.app.method.set(method)
            self.app.list_current_directory()
            self.app.terminal.write.assert_called_with('pwd -P; ls -lah\r')
        self.app.terminal.write.reset_mock()
        for state in ('calculating', 'disconnecting', 'docker_busy'):
            setattr(self.app, state, True)
            self.app.list_current_directory()
            setattr(self.app, state, False)
        self.app.connected = False
        self.app.list_current_directory()
        self.app.terminal.write.assert_not_called()

    def test_busy_does_not_send(self):
        for state in ('calculated', 'disconnecting', 'disconnected'):
            self.app.calculating = state == 'calculated'
            self.app.disconnecting = state == 'disconnecting'
            self.app.connected = state != 'disconnected'
            self.app.check_current_location()
        self.app.terminal.write.assert_not_called()


class ComposeVersionTests(unittest.TestCase):
    def test_yml_yaml_selection_saved_and_cancel_preserved(self):
        for suffix in ('.yml', '.yaml'):
            with tempfile.TemporaryDirectory() as folder:
                settings = Path(folder) / 'compose-path.txt'
                app = Harness()
                selected = str(Path(folder) / ('compose' + suffix))
                with patch('app_code.docker_controls.filedialog.askopenfilename', return_value=selected) as dialog, patch('app_code.docker_controls.SETTINGS_FOLDER', Path(folder)), patch('app_code.docker_controls.SETTINGS_FILE', settings):
                    LocalControls.choose_yaml(app)
                    self.assertEqual(app.compose_path.get(), selected)
                    self.assertEqual(settings.read_text(), selected)
                    self.assertEqual(LocalControls.load_path(app), selected)
                    self.assertEqual(dialog.call_args.kwargs['filetypes'][0][1], ('*.yml', '*.yaml'))
                    dialog.return_value = ''
                    LocalControls.choose_yaml(app)
                    self.assertEqual(app.compose_path.get(), selected)
                    self.assertFalse(Path(selected).exists())

    def test_version_file_and_title_source(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(VERSION, '0.2.0')
        self.assertEqual((root / 'VERSION').read_text().strip(), VERSION)
        self.assertIn('self.title(f"Quantum ESPRESSO Controller v{VERSION}")', (root / 'app_code/window.py').read_text())
