"""SFTP operations, independent of Tk and the interactive calculation terminal."""
import errno
import hashlib
import os
import posixpath as pp
import shutil
import ssl
import stat
import tempfile
import uuid
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlsplit

TEXT_LIMIT = 4 * 1024 * 1024


def verified_ssl_context():
    """Use the operating system trust store when available, without disabling TLS checks."""
    try:
        import truststore
    except ImportError:
        return ssl.create_default_context()
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def child_path(folder, name):
    if not name or name in ('.', '..') or any(c in name for c in '/\\\x00\r\n'):
        raise ValueError('Enter one file or folder name, without slashes or line breaks.')
    return pp.join(folder, name)


class RemoteFiles:
    def __init__(self, client, sftp):
        self.client, self.sftp = client, sftp
        self.home = sftp.normalize('.')

    @classmethod
    def connect(cls, host, username, password):
        import paramiko
        client = paramiko.SSHClient()
        client.load_system_host_keys()
        # Trust only keys already verified by the normal SSH connection.
        client.set_missing_host_key_policy(paramiko.RejectPolicy())
        try:
            client.connect(host, username=username, password=password or None,
                           timeout=20, auth_timeout=30, banner_timeout=20)
            sftp = client.open_sftp()
            sftp.get_channel().settimeout(30)
            return cls(client, sftp)
        except Exception:
            client.close()
            raise
        finally:
            password = None

    def close(self):
        self.client.close()

    def resolve(self, folder, path):
        if path == '~':
            path = self.home
        elif path.startswith('~/'):
            path = pp.join(self.home, path[2:])
        return self.sftp.normalize(pp.join(folder, path))

    def listing(self, folder, path):
        target = self.resolve(folder, path)
        entries = self.sftp.listdir_attr(target)
        return target, sorted(entries, key=lambda a: (not stat.S_ISDIR(a.st_mode), a.filename.lower()))

    def absent(self, path):
        try:
            self.sftp.lstat(path)
        except OSError as error:
            if error.errno == errno.ENOENT:
                return
            raise
        raise FileExistsError('Destination already exists: ' + path)

    def regular(self, path):
        info = self.sftp.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Select a regular file. Links and special files cannot be edited or transferred.')
        return info

    def read_text(self, path):
        if self.regular(path).st_size > TEXT_LIMIT:
            raise ValueError('The editor supports files up to 4 MiB. Download larger files to view them.')
        with self.sftp.open(path, 'rb') as source:
            data = source.read(TEXT_LIMIT + 1)
        if len(data) > TEXT_LIMIT or b'\0' in data:
            raise ValueError('This file is too large or contains binary data. Download it instead.')
        return data.decode('utf-8'), hashlib.sha256(data).hexdigest()

    def _publish(self, path, writer, replace=False, expected=None):
        temp = pp.join(pp.dirname(path), '.qm-transfer-' + uuid.uuid4().hex)
        created = False
        try:
            with self.sftp.open(temp, 'wx') as target:
                created = True
                writer(target)
            if replace:
                info = self.regular(path)
                if expected is not None and self.read_text(path)[1] != expected:
                    raise RuntimeError('The server file changed since you opened it. Reopen it before saving.')
                self.sftp.chmod(temp, stat.S_IMODE(info.st_mode))
                # Atomic overwrite extension supported by OpenSSH SFTP; no unsafe fallback.
                self.sftp.posix_rename(temp, path)
            else:
                self.absent(path)
                self.sftp.rename(temp, path)
            created = False
        finally:
            if created:
                try:
                    self.sftp.remove(temp)
                except OSError:
                    pass

    def save_text(self, path, text, expected=None):
        data = text.encode('utf-8')
        if len(data) > TEXT_LIMIT:
            raise ValueError('The editor supports files up to 4 MiB.')
        self._publish(path, lambda target: target.write(data), replace=expected is not None, expected=expected)
        return hashlib.sha256(data).hexdigest()

    def upload(self, source, destination):
        with open(source, 'rb') as reader:
            self._publish(destination, lambda target: shutil.copyfileobj(reader, target, 256 * 1024))

    def download(self, source, destination):
        self.regular(source)
        destination = Path(destination)
        # Stage beside destination; preserve the original if transfer fails.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as target:
                temporary = Path(target.name)
                with self.sftp.open(source, 'rb') as reader:
                    shutil.copyfileobj(reader, target, 256 * 1024)
            os.replace(temporary, destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def fetch_url(self, url, destination):
        if urlsplit(url).scheme not in ('http', 'https'):
            raise ValueError('Use an http:// or https:// download URL.')
        with urlopen(url, timeout=30, context=verified_ssl_context()) as source:
            if urlsplit(source.url).scheme not in ('http', 'https'):
                raise ValueError('The download redirected to an unsupported URL.')
            self._publish(destination, lambda target: shutil.copyfileobj(source, target, 256 * 1024))

    def rename(self, source, destination):
        self.absent(destination)
        self.sftp.rename(source, destination)

    def copy(self, source, destination):
        source = pp.normpath(source)
        destination = pp.normpath(destination)
        if destination == source or destination.startswith(source.rstrip('/') + '/'):
            raise ValueError('Choose a destination outside the source folder.')
        self.absent(destination)
        info = self.sftp.lstat(source)
        if stat.S_ISDIR(info.st_mode):
            self.sftp.mkdir(destination)
            # On failure, keep completed files and report it; never erase partial work silently.
            for entry in self.sftp.listdir_attr(source):
                self.copy(child_path(source, entry.filename), child_path(destination, entry.filename))
        elif stat.S_ISREG(info.st_mode):
            with self.sftp.open(source, 'rb') as reader:
                self._publish(destination, lambda target: shutil.copyfileobj(reader, target, 256 * 1024))
        else:
            raise ValueError('Copy does not follow symbolic links or copy special files: ' + source)

    def delete(self, path):
        if pp.normpath(path) in ('/', self.home):
            raise ValueError('Cannot delete the root or home directory.')
        info = self.sftp.lstat(path)
        if stat.S_ISDIR(info.st_mode):
            for entry in self.sftp.listdir_attr(path):
                self.delete(child_path(path, entry.filename))
            self.sftp.rmdir(path)
        else:
            self.sftp.remove(path)  # Unlinks symlinks, never follows them.
