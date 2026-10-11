"""PyInstaller runtime hook — jalan SEBELUM kode pengguna di setiap frozen exe.

Menghapus var env warisan bootloader (_MEIPASS2, _PYI_APPLICATION_HOME_DIR,
_PYI_ARCHIVE_FILE, _PYI_PARENT_PROCESS_LEVEL, _PYIBoot_SPLASH_PORT,
PYINSTALLER_RESET_ENVIRONMENT).  Var ini sudah dibaca bootloader untuk boot
proses ini — menghapusnya di sini AMAN untuk exe itu sendiri, dan memutus
warisan ke setiap subprocess.Popen yang exe ini panggil.  Cegah
PYIBOOT01_BOOTSTRAP "Failed to obtain/convert traceback" di frozen child.
"""
import os

for _v in (
    "_MEIPASS2",
    "_PYI_APPLICATION_HOME_DIR",
    "_PYI_ARCHIVE_FILE",
    "_PYI_PARENT_PROCESS_LEVEL",
    "_PYIBoot_SPLASH_PORT",
    "PYINSTALLER_RESET_ENVIRONMENT",
):
    os.environ.pop(_v, None)
