"""PyInstaller runtime hook — universal crash logger per frozen exe.

Frozen windowed exe (console=False, stderr NUL/None) membuat PyInstaller
gagal memformat traceback saat exception tak tertangkap → dialog generik
"Failed to obtain/convert traceback!" tanpa isi.  Hook ini pasang
``sys.excepthook`` + ``threading.excepthook`` yang menulis traceback
lengkap ke ``<exe_dir>/logs/<exe_stem>_crash.log``.

Aman disandingkan dengan ``_install_crash_logger()`` in-source di
``launcher_gui.py`` — flag idempoten ``_crash_logger_armed`` menjaga
excepthook tidak dipasang ganda.
"""
import os
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

if getattr(sys, "frozen", False):
    try:
        _exe_dir = Path(sys.executable).resolve().parent
        _stem = Path(sys.executable).stem  # HANZTRADE_Control, HANZTRADE_Runner, dst.
        _log_dir = _exe_dir / "logs"
        _log_dir.mkdir(parents=True, exist_ok=True)
        _crash_file = _log_dir / f"{_stem}_crash.log"

        def _write(what: str) -> None:
            try:
                with open(_crash_file, "a", encoding="utf-8") as fh:
                    fh.write(what)
            except Exception:
                pass

        def _handler(exc_type, exc, tb):
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            _write(f"\n===== [{ts}] {exc_type.__name__}: {exc} =====\n")
            _write("".join(traceback.format_exception(exc_type, exc, tb)))
            try:
                if sys.__stderr__ is not None:
                    sys.__stderr__.write(
                        f"\n[{ts}] UNCAUGHT {exc_type.__name__}: {exc}\n"
                        + "".join(traceback.format_exception(exc_type, exc, tb))
                    )
            except Exception:
                pass

        sys.excepthook = _handler
        threading.excepthook = lambda args: _handler(
            args.exc_type, args.exc_value, args.exc_traceback
        )
        # Bendera untuk _install_crash_logger() in-source (idempoten).
        try:
            import builtins as _b
            setattr(_b, "_crash_logger_armed", True)
        except Exception:
            pass
    except Exception:
        pass  # jangan pernah gagal startup karena logger
