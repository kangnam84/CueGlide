"""Write-only endpoint credentials; Windows DPAPI protects bytes at rest."""
import ctypes
import hashlib
import os
from pathlib import Path
import tempfile
import threading


class MemorySecretsStore:
    """Explicit injectable test store; never selected as a production fallback."""
    def __init__(self):
        self._values = {}
    def get(self, endpoint_id):
        return self._values.get(endpoint_id, '')
    def set(self, endpoint_id, value):
        if not isinstance(value, str): raise ValueError('invalid key')
        self._values[endpoint_id] = value
    def delete(self, endpoint_id):
        self._values.pop(endpoint_id, None)


class SecretsStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.lock = threading.RLock()

    def _path(self, endpoint_id):
        return self.directory / (hashlib.sha256(endpoint_id.encode()).hexdigest() + '.dpapi')

    @staticmethod
    def _crypt(data, protect):
        if os.name != 'nt':
            raise OSError('credential storage unavailable')  # Keychain integration stub
        from ctypes import wintypes as w
        class Blob(ctypes.Structure):
            _fields_ = [('size', w.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        source, result = Blob(len(data), buffer), Blob()
        library = ctypes.WinDLL('crypt32', use_last_error=True)
        function = library.CryptProtectData if protect else library.CryptUnprotectData
        function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]
        function.restype = w.BOOL
        free = ctypes.WinDLL('kernel32', use_last_error=True).LocalFree
        free.argtypes, free.restype = [ctypes.c_void_p], ctypes.c_void_p
        if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise OSError('credential storage failed')
        try:
            return ctypes.string_at(result.data, result.size)
        finally:
            free(result.data)

    def get(self, endpoint_id):
        with self.lock:
            try: data = self._path(endpoint_id).read_bytes()
            except FileNotFoundError: return ''
            return self._crypt(data, False).decode('utf-8')

    def set(self, endpoint_id, value):
        if not isinstance(value, str): raise ValueError('invalid key')
        if not value: return self.delete(endpoint_id)
        encrypted = self._crypt(value.encode('utf-8'), True)
        with self.lock:
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(dir=self.directory)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(encrypted)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(name, self._path(endpoint_id))
            finally: Path(name).unlink(missing_ok=True)

    def delete(self, endpoint_id):
        with self.lock: self._path(endpoint_id).unlink(missing_ok=True)
