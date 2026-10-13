#!/usr/bin/env python3
"""Provision profile homes only. Does not start agents, tools, posts or deployments."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def select_agents(catalog, ids=None, division=None, all_agents=False):
    agents = catalog['agents']
    if ids:
        requested = set(ids.split(','))
        unknown = requested - {a['id'] for a in agents}
        if unknown:
            raise ValueError('ID tidak dikenal: ' + ', '.join(sorted(unknown)))
        return [a for a in agents if a['id'] in requested]
    if division:
        selected = [a for a in agents if a['division'] == division]
        if not selected:
            raise ValueError('Divisi tidak ditemukan: ' + division)
        return selected
    if all_agents:
        return agents
    return [a for a in agents if a['origin'] == 'proposed-new']


def validate_catalog(catalog):
    import re
    seen = set()
    for a in catalog['agents']:
        if not re.fullmatch(r'[a-z][a-z0-9-]{1,63}', a['id']):
            raise ValueError('ID tidak valid')
        if a['id'] in seen or a['profileName'] != 'dats-' + a['id']:
            raise ValueError('ID duplikat atau profileName tidak cocok')
        seen.add(a['id'])


def create_one(agent, home, binary, apply=False):
    destination = home / 'profiles' / agent['profileName']
    # Refuse any occupied or symlink path, including partially-created profiles.
    if destination.exists() or destination.is_symlink():
        return {'id': agent['id'], 'status': 'skipped-existing'}
    if not apply:
        return {'id': agent['id'], 'status': 'planned', 'profile': agent['profileName']}
    env = dict(os.environ, HERMES_HOME=str(home))
    result = subprocess.run([binary, 'profile', 'create', agent['profileName']],
                            env=env, capture_output=True, text=True)
    if result.returncode != 0:
        # CLI output can contain local configuration: do not dump it to logs.
        return {'id': agent['id'], 'status': 'failed', 'reason': 'Hermes profile create gagal; periksa CLI lokal. Output tidak dicetak.'}
    if not destination.is_dir() or destination.is_symlink():
        return {'id': agent['id'], 'status': 'failed', 'reason': 'Lokasi profile berbeda dari kontrak; tidak menulis template.'}
    try:
        soul = destination / 'SOUL.md'
        if soul.is_symlink():
            raise ValueError('SOUL.md berupa symlink')
        # Only profiles successfully created in this call may be initialized.
        template = (ROOT / 'personas' / (agent['id'] + '.md')).read_text(encoding='utf-8')
        if soul.exists():
            backup = destination / 'SOUL.before-dats.md'
            with backup.open('x', encoding='utf-8') as f:
                f.write(soul.read_text(encoding='utf-8'))
        soul.write_text(template, encoding='utf-8')
        with (destination / 'dats-template.json').open('x', encoding='utf-8') as f:
            json.dump({'provisionedBy': 'dats-agent-factory-reference',
                       'runtimeVerified': False, 'template': agent}, f, ensure_ascii=False, indent=2)
        contract = ROOT / 'profiles' / (agent['id'] + '.json')
        if contract.is_file():
            with (destination / 'dats-role-contract.json').open('x', encoding='utf-8') as f:
                f.write(contract.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return {'id': agent['id'], 'status': 'partial', 'reason': type(exc).__name__ + '; profile dibuat, inisialisasi perlu diperiksa manual.'}
    return {'id': agent['id'], 'status': 'created-unverified', 'profile': agent['profileName']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--ids', help='ID dipisahkan koma')
    group.add_argument('--division', help='Nama divisi persis seperti katalog')
    group.add_argument('--all', action='store_true', help='Pilih seluruh 100 profil; existing tetap dilewati')
    parser.add_argument('--apply', action='store_true', help='Buat profil; tanpa flag ini hanya preview')
    parser.add_argument('--hermes-home', help='Root Hermes existing, path absolut; wajib untuk --apply')
    parser.add_argument('--hermes-bin', default='hermes')
    parser.add_argument('--list', action='store_true', help='Tampilkan seluruh katalog')
    args = parser.parse_args()
    catalog = json.loads((ROOT / 'config/catalog.json').read_text(encoding='utf-8'))
    validate_catalog(catalog)
    if args.list:
        for a in catalog['agents']:
            print(f"{a['id']:30} {a['division']:22} {a['displayName']}")
        return 0
    if args.apply and not args.hermes_home:
        parser.error('--apply memerlukan --hermes-home agar target eksplisit')
    home = Path(args.hermes_home or os.environ.get('HERMES_HOME', str(Path.home() / '.hermes')))
    if not home.is_absolute():
        parser.error('--hermes-home harus absolut')
    if args.apply and not home.is_dir():
        parser.error('Root Hermes harus sudah ada; jalankan setup instalasi terlebih dahulu')
    binary = shutil.which(args.hermes_bin) if args.apply else args.hermes_bin
    if args.apply and not binary:
        parser.error('CLI Hermes tidak ditemukan')
    try:
        selected = select_agents(catalog, args.ids, args.division, args.all)
    except ValueError as exc:
        parser.error(str(exc))
    # One provisioner at a time. No stale-lock auto deletion after crashes.
    lock = home / '.dats-profile-create.lock'
    locked = False
    results = []
    try:
        if args.apply:
            lock.mkdir(mode=0o700)
            locked = True
        for agent in selected:
            result = create_one(agent, home, binary, args.apply)
            results.append(result)
            print(json.dumps(result, ensure_ascii=False))
    except FileExistsError:
        parser.error('Provisioner lock sudah ada; periksa proses aktif sebelum menghapus lock manual')
    finally:
        if locked:
            lock.rmdir()
    return 1 if any(r['status'] in ('failed', 'partial') for r in results) else 0


if __name__ == '__main__':
    sys.exit(main())
