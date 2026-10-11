"""Pencarian `.env` saat frozen (PyInstaller) harus menemukan kredensial.

Bug badge ALGO "terbalik" (Reported 2026-09-11): exe frozen di `dist/`
menjalankan `load_dotenv()` dari cwd, padahal `.env` berada di root proyek /
folder exe -> kredensial kosong -> connect gagal -> badge OFF walau MT5 ON.

Fix `_env_default_path()` (bot/mt5_client.py): saat frozen, cari `.env`
berurutan di folder exe -> induk exe -> cwd. Saat script, sumber kebenaran
tetap cwd normal (return None -> load_dotenv() default).

`_env_default_path` murni path-resolution -- tidak butuh terminal MT5.
Dikunci di sini supaya memperbaiki cwd-an fungsi lain tidak pernah
diam-diam mengganti sumber `.env`.
"""

from __future__ import annotations

import sys

import pytest

from bot import mt5_client


def _patch_frozen(monkeypatch, frozen: bool | None, executable: str):
    if frozen is None:
        # Script mode: sengaja HAPUS properti -- pengujian harus lulus tanpa
        # mengandalkan siapa yang men-set sys.frozen terlebih dahulu.
        try:
            monkeypatch.delattr(sys, "frozen")
        except AttributeError:
            pass
    else:
        monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable), raising=False)


def test_script_mode_returns_none(tmp_path, monkeypatch):
    """Non-frozen: jangan tentukan path -- load_dotenv() dipanggil tanpa arg (cwd)."""
    _patch_frozen(monkeypatch, frozen=None, executable=str(tmp_path / "x"))
    assert mt5_client._env_default_path() is None


def test_frozen_finds_env_in_exe_dir(tmp_path, monkeypatch):
    """Frozen: `.env` di folder exe adalah pilihan pertama (aturan CARA_PAKAI)."""
    exe_dir = tmp_path / "folder_exe"
    exe_dir.mkdir()
    exe = exe_dir / "app.exe"
    (exe_dir / ".env").write_text("MT5_LOGIN=1\n")
    _patch_frozen(monkeypatch, frozen=True, executable=str(exe))

    found = mt5_client._env_default_path()
    assert found == str(tmp_path / "folder_exe" / ".env")


def test_frozen_falls_back_to_exe_parent(tmp_path, monkeypatch):
    """Frozen: `.env` di induk exe dipakai bila folder exe kosong (kasus dist/)."""
    exe = tmp_path / "dist" / "app.exe"
    (tmp_path / ".env").write_text("MT5_LOGIN=1\n")
    _patch_frozen(monkeypatch, frozen=True, executable=str(exe))

    found = mt5_client._env_default_path()
    assert found == str(tmp_path / ".env")


def test_frozen_never_finds_returns_exe_env_path(tmp_path, monkeypatch):
    """Frozen tanpa `.env` di mana pun: kembalikan path folder exe yang jelas
    gagal -- CHAOS terlihat (load_dotenv baca file tak ada), bukan cwd."""

    # .env di exe_dir, induk, maupun cwd kosong
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    exe = dist_dir / "app.exe"
    _patch_frozen(monkeypatch, frozen=True, executable=str(exe))
    monkeypatch.chdir(dist_dir)

    assert mt5_client._env_default_path() == str(dist_dir / ".env")