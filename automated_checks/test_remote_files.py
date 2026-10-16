"""Offline filesystem-backed SFTP regression tests; never contact the school."""
import errno
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from app_code.remote_files import RemoteFiles, child_path
from app_code.remote_files_window import qe_command, visible_remote_entries


class FakeSFTP:
    def __init__(self, root):
        self.root = Path(root).resolve()
        (self.root / 'home').mkdir()

    def path(self, path):
        return self.root / path.lstrip('/')

    def normalize(self, path):
        return '/home' if path == '.' else '/' + str(self.path(path).resolve().relative_to(self.root))

    def lstat(self, path):
        return self.path(path).lstat()

    def listdir_attr(self, path):
        return [SimpleNamespace(filename=p.name, st_mode=p.lstat().st_mode, st_size=p.lstat().st_size)
                for p in self.path(path).iterdir()]

    def open(self, path, mode):
        return self.path(path).open('xb' if mode == 'wx' else mode)

    def mkdir(self, path):
        self.path(path).mkdir()

    def remove(self, path):
        self.path(path).unlink()

    def rmdir(self, path):
        self.path(path).rmdir()

    def chmod(self, path, mode):
        self.path(path).chmod(mode)

    def rename(self, source, destination):
        if self.path(destination).exists() or self.path(destination).is_symlink():
            raise FileExistsError(destination)
        self.path(source).rename(self.path(destination))

    def posix_rename(self, source, destination):
        self.path(source).replace(self.path(destination))


class RemoteFileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sftp = FakeSFTP(self.temp.name)
        self.files = RemoteFiles(Mock(), self.sftp)

    def test_navigation_and_hidden_files(self):
        self.files.save_text('/home/.hidden', 'x')
        self.sftp.mkdir('/home/folder with spaces')
        path, entries = self.files.listing('/home/folder with spaces', '~')
        self.assertEqual(path, '/home')
        self.assertEqual([e.filename for e in entries], ['folder with spaces', '.hidden'])

    def test_server_browser_hides_dotfiles_by_default_and_can_show_them(self):
        entries = [SimpleNamespace(filename=name) for name in ('basic', '.config', 'Si.UPF', '.bashrc')]
        self.assertEqual([entry.filename for entry in visible_remote_entries(entries)], ['basic', 'Si.UPF'])
        self.assertEqual(visible_remote_entries(entries, show_hidden=True), entries)

    def test_create_edit_conflict_and_atomic_save(self):
        path = '/home/basic.in'
        digest = self.files.save_text(path, 'first')
        self.sftp.chmod(path, 0o640)
        self.assertEqual(self.files.read_text(path), ('first', digest))
        new_digest = self.files.save_text(path, 'second', digest)
        self.assertEqual(stat.S_IMODE(self.sftp.lstat(path).st_mode), 0o640)
        with self.assertRaisesRegex(RuntimeError, 'changed'):
            self.files.save_text(path, 'stale', digest)
        self.assertEqual(self.files.read_text(path), ('second', new_digest))
        self.assertEqual(list(self.sftp.path('/home').iterdir()), [self.sftp.path(path)])

    def test_existing_file_never_overwritten_by_create_upload_copy(self):
        self.files.save_text('/home/source', 'new')
        self.files.save_text('/home/existing', 'original')
        for operation in [lambda: self.files.save_text('/home/existing', 'new'),
                          lambda: self.files.copy('/home/source', '/home/existing'),
                          lambda: self.files.upload(self.sftp.path('/home/source'), '/home/existing')]:
            with self.assertRaises(FileExistsError):
                operation()
        self.assertEqual(self.files.read_text('/home/existing')[0], 'original')

    def test_upload_download_roundtrip_binary(self):
        data = bytes(range(256)) * 20
        local = Path(self.temp.name) / 'local.bin'
        local.write_bytes(data)
        self.files.upload(local, '/home/upload.bin')
        local.write_bytes(b'old')
        self.files.download('/home/upload.bin', local)
        self.assertEqual(local.read_bytes(), data)
        with self.assertRaises(ValueError):
            self.files.read_text('/home/upload.bin')

    def test_failed_download_preserves_local_file(self):
        self.files.save_text('/home/file', 'remote')
        local = Path(self.temp.name) / 'download'
        local.write_text('original')
        with patch('app_code.remote_files.shutil.copyfileobj', side_effect=OSError('connection lost')):
            with self.assertRaises(OSError):
                self.files.download('/home/file', local)
        self.assertEqual(local.read_text(), 'original')

    def test_copy_move_and_delete_nested_folders(self):
        self.sftp.mkdir('/home/source')
        self.files.save_text('/home/source/a', 'data')
        self.files.copy('/home/source', '/home/copy')
        self.files.rename('/home/copy', '/home/moved')
        self.files.delete('/home/source')
        self.assertEqual(self.files.read_text('/home/moved/a')[0], 'data')
        with self.assertRaises(ValueError):
            self.files.copy('/home/moved', '/home/moved/sub')
        for path in ('/', '/home'):
            with self.assertRaises(ValueError):
                self.files.delete(path)

    def test_symlinks_not_followed_on_delete_or_edit(self):
        self.files.save_text('/home/keep', 'safe')
        self.sftp.path('/home/link').symlink_to(self.sftp.path('/home/keep'))
        with self.assertRaises(ValueError):
            self.files.save_text('/home/link', 'bad', 'digest')
        with self.assertRaises(ValueError):
            self.files.copy('/home/link', '/home/copy')
        self.files.delete('/home/link')
        self.assertEqual(self.files.read_text('/home/keep')[0], 'safe')

    def test_permission_error_is_not_treated_as_missing(self):
        with patch.object(self.sftp, 'lstat', side_effect=PermissionError(errno.EACCES, 'denied')):
            with self.assertRaises(PermissionError):
                self.files.absent('/home/no-access')

    def test_invalid_names_and_url_schemes(self):
        for name in ('..', '', '/absolute', 'a/b', 'a\ncommand'):
            with self.assertRaises(ValueError):
                child_path('/home', name)
        with self.assertRaises(ValueError):
            self.files.fetch_url('file:///etc/passwd', '/home/download')

    def test_url_download_publishes_content_with_verified_tls_context(self):
        import io
        import ssl
        from unittest.mock import MagicMock
        from app_code.remote_files import verified_ssl_context
        context = verified_ssl_context()
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        response = MagicMock()
        body = io.BytesIO(b'QE input data')
        body.url = 'https://example.test/calculation.in'
        response.__enter__.return_value = body
        with patch('app_code.remote_files.urlopen', return_value=response) as open_url:
            self.files.fetch_url('https://example.test/calculation.in', '/home/calculation.in')
        open_url.assert_called_once()
        self.assertEqual(self.files.read_text('/home/calculation.in')[0], 'QE input data')

    @unittest.skipIf(os.name == 'nt', 'POSIX command execution')
    def test_qe_command_quotes_paths_and_preserves_existing_output(self):
        folder = Path(self.temp.name) / "work QE 'test'"
        folder.mkdir()
        executable = folder / 'pw.x'
        executable.write_text('#!/bin/sh\nprintf "JOB DONE.\\n"\n')
        executable.chmod(0o755)
        environment = dict(os.environ, PATH=str(folder) + os.pathsep + os.environ['PATH'])
        command = qe_command(str(folder), 'input ; false.in', 'basic.out')
        first = subprocess.run(['/bin/sh', '-c', command], env=environment, capture_output=True)
        self.assertEqual(first.returncode, 0)
        second = subprocess.run(['/bin/sh', '-c', command], env=environment, capture_output=True)
        self.assertNotEqual(second.returncode, 0)
        self.assertEqual((folder / 'basic.out').read_text(), 'JOB DONE.\n')

    def test_host_key_rejection_and_failed_connection_cleanup(self):
        import sys
        client = Mock()
        client.connect.side_effect = RuntimeError('authentication failed')
        paramiko = Mock()
        paramiko.SSHClient.return_value = client
        with patch.dict(sys.modules, {'paramiko': paramiko}):
            with self.assertRaises(RuntimeError):
                RemoteFiles.connect('server', 'student', 'secret')
        client.load_system_host_keys.assert_called_once()
        client.set_missing_host_key_policy.assert_called_once_with(paramiko.RejectPolicy.return_value)
        client.close.assert_called_once()
