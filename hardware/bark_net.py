"""HomeSound's Windows HTTPS transport. The caller controls consent and expiry."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import subprocess
import threading
import time


def system_curl():
    """Use the installed Windows binary, never a program from Downloads or PATH."""
    if os.name != 'nt':
        return None
    try:
        getdir = ctypes.WinDLL('kernel32.dll', use_last_error=True).GetSystemDirectoryW
        getdir.argtypes = [wintypes.LPWSTR, wintypes.UINT]
        getdir.restype = wintypes.UINT
        buf = ctypes.create_unicode_buffer(32768)
        if 0 < getdir(buf, len(buf)) < len(buf):
            exe = Path(buf.value) / 'curl.exe'
            if exe.is_absolute() and exe.is_file():
                return str(exe)
    except (OSError, AttributeError):
        pass
    return None


def _stop(proc):
    try:
        if proc.poll() is None:
            proc.kill()
    except OSError:
        pass


def exchange(exe, body, timeout, cancel):
    """One call. Return HTTP status, response, possible submission and public error."""
    deadline = time.monotonic() + timeout
    if not isinstance(body,bytes) or not body:
        return 0, b'', False, 'BK-LOCAL'
    if cancel.is_set() or timeout < .1:
        return 0, b'', False, 'expired'
    args = [str(exe), '-q', '--silent', '--proto', '=https',
            '--max-time', f'{timeout:.3f}', '--connect-timeout', f'{min(8, timeout):.3f}',
            '--max-filesize', '8192', '--write-out', r'\n%{http_code} %{size_upload}',
            '--header', 'Accept: application/json', '--user-agent', 'HomeSound/3.4.3']
    # Secrets stay in the JSON request body on stdin. The host and path are fixed.
    args.extend(['--header', 'Content-Type: application/json; charset=utf-8',
                 '--data-binary', '@-', 'https://api.day.app/push'])
    try:
        proc = subprocess.Popen(args, cwd=os.path.dirname(str(exe)) or None,
                                stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=False,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, ValueError):
        return 0, b'', False, 'BK-LOCAL'
    done = threading.Event()

    def monitor():
        while not done.wait(.08):
            if cancel.is_set():
                _stop(proc)
                break
    try:
        threading.Thread(target=monitor, daemon=True, name='Bark-stop').start()
        left = deadline - time.monotonic()
        if cancel.is_set() or left <= 0:
            _stop(proc)
            proc.communicate()
            return 0, b'', False, 'expired'
        out, _ = proc.communicate(input=body, timeout=left + .25)
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
        _stop(proc)
        try:
            proc.communicate(timeout=1)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass
        return 0, b'', True, 'BK-TIME' if isinstance(exc, subprocess.TimeoutExpired) else 'BK-LOCAL'
    finally:
        done.set()

    if cancel.is_set():
        return 0, b'', True, 'expired'
    raw, newline, trailer = out.rpartition(b'\n')
    match = re.fullmatch(rb'(\d{3})(?: (\d+)(?:\.0+)?)?', trailer.strip()) if newline else None
    code = int(match.group(1)) if match else 0
    if proc.returncode:
        err = {5:'BK-DNS', 6:'BK-DNS', 7:'BK-CONNECT', 28:'BK-TIME', 35:'BK-TLS',
               51:'BK-CERT', 60:'BK-CERT', 77:'BK-CERT', 63:'BK-REPLY', 52:'BK-REPLY',
               56:'BK-CONNECT', 55:'BK-CONNECT'}.get(proc.returncode, 'BK-LOCAL')
        # If a request may have reached Bark, never replay it.
        sent = proc.returncode not in (5, 6, 7, 35, 51, 60, 77)
        if code == 429:
            return code, b'', True, ''
        if proc.returncode == 28 and code == 0 and match and match.group(2) == b'0':
            sent = False
        return 0, b'', sent, err
    if not 100 <= code <= 599 or len(raw) > 8192:
        return 0, b'', True, 'BK-REPLY'
    return code, raw, True, ''
