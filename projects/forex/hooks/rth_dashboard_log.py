"""
PyInstaller runtime hook — dijalankan SEBELUM kode pengguna apapun.

Saat console=False, sys.stdout dan sys.stderr bisa None atau NUL-stub.
Hook ini selalu redirect ke logs/dashboard.log saat frozen.
"""
import sys
import os
import pathlib

if getattr(sys, "frozen", False):
    # Tulis ke path absolut dulu untuk debug, lalu ke log relatif exe
    _debug_paths = [
        r"C:\Users\hanzc\AppData\Local\Temp\dashboard_hook_debug.txt",
    ]
    try:
        _exe = sys.executable
        _exe_dir = pathlib.Path(_exe).resolve().parent
        _log_dir = _exe_dir / "logs"
        _log_dir.mkdir(parents=True, exist_ok=True)
        _log_path = _log_dir / "dashboard.log"
        _debug_paths.append(str(_log_path))
    except Exception as _path_err:
        _log_path = pathlib.Path(r"C:\Users\hanzc\AppData\Local\Temp\dashboard_fallback.log")

    _f = None
    for _dp in reversed(_debug_paths):
        try:
            _f = open(_dp, "a", encoding="utf-8", buffering=1)
            _f.write(f"[rth] frozen={getattr(sys,'frozen',False)}\n")
            _f.write(f"[rth] sys.executable={getattr(sys,'executable','?')}\n")
            _f.write(f"[rth] stdout_type={type(sys.stdout).__name__}\n")
            _f.flush()
            break
        except Exception:
            _f = None

    if _f is None:
        try:
            _f = open(os.devnull, "w")
        except Exception:
            pass

    if _f is not None:
        class _EarlyOut:
            def write(self, s):
                try: _f.write(s); _f.flush()
                except Exception: pass
            def flush(self):
                try: _f.flush()
                except Exception: pass
            def fileno(self): return _f.fileno()
            def isatty(self): return False
        _out = _EarlyOut()
        sys.stdout = _out
        sys.stderr = _out
