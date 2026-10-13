"""Stage and install DATS Command Center on CT105 over the pinned SSH bridge.

Inspect mode is read-only. Execute mode requires an explicit approval token and
never copies credentials from this machine: the Commander supplies .env.local
on CT105 out of band.
"""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import sys
import tarfile
import time

APPROVAL = "DEPLOY_DATS_CT105"
EXCLUDES = {".git", ".claude", "env", "node_modules", "logs", "__pycache__", ".env", ".env.local", "projects", "model object"}
AUDIO_DIRECTORIES = {"playlist sound", "adzan"}
DEPLOY_ENV_KEYS = {"HERMES_SSH_DOC", "HERMES_SSH_HOSTKEY_SHA256", "HERMES_SSH_KEY", "HERMES_PYTHON"}


def load_deploy_environment(root):
    """Load only the pinned SSH bridge settings; never print or export app secrets."""
    env_file = Path(root) / ".env.local"
    if not env_file.is_file():
        values = {}
    else:
        from dotenv import dotenv_values
        values = dotenv_values(env_file)
    for name, value in values.items():
        if name in DEPLOY_ENV_KEYS and value and not os.environ.get(name):
            os.environ[name] = value
    default_key = Path(root) / "env" / "DATS_SSH_KEY"
    if default_key.is_file() and not os.environ.get("HERMES_SSH_KEY"):
        os.environ["HERMES_SSH_KEY"] = str(default_key)


def bridge():
    spec = importlib.util.spec_from_file_location("b", Path(__file__).with_name("hermes-ssh.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_archive(root, out_path, include_glb=False):
    root = Path(root).resolve()
    count = 0
    with tarfile.open(out_path, "w:gz") as archive:
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            parts = relative.parts
            if any(part in EXCLUDES for part in parts):
                continue
            if len(parts)>1 and parts[0]=="update" and parts[1]=="staging":
                continue
            if not path.is_file():
                continue
            in_audio_directory = bool(parts and parts[0] in AUDIO_DIRECTORIES and len(parts) == 2)
            ignored_suffixes = {".log", ".zip", ".mp4", ".ex5", ".apk", ".aab"}
            if path.suffix.lower() == ".mp3" and not in_audio_directory:
                continue
            if not include_glb:
                ignored_suffixes.add(".glb")
            if path.suffix.lower() in ignored_suffixes:
                continue
            archive.add(path, arcname=str(relative))
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approval")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--include-glb", action="store_true", help="Include mosque GLB assets in the staged release")
    args = parser.parse_args()
    if args.execute and args.approval != APPROVAL:
        parser.error("Exact Commander approval token required")

    root = Path(args.root).resolve()
    load_deploy_environment(root)
    receipt = {"mode": "execute" if args.execute else "inspect", "at": int(time.time()), "steps": []}

    client, key = bridge().connect()
    try:
        _, out, _ = client.exec_command(
            "echo CT105=$(hostname); echo NODE=$(command -v node || echo none); "
            "echo CLOUDFLARED=$(command -v cloudflared || echo none); "
            "echo PORT12801=$(ss -ltn 2>/dev/null | grep -c ':12801' || true); "
            "echo APP=$(test -d /opt/dats-command-center && echo present || echo absent); "
            "echo UNIT=$(systemctl is-enabled dats-command-center 2>/dev/null || echo absent)",
            timeout=30,
        )
        receipt["host"] = dict(
            line.split("=", 1) for line in out.read().decode("utf-8", "replace").strip().splitlines() if "=" in line
        )
        receipt["steps"].append({"operation": "inspect"})

        if args.execute:
            archive_path = root / "logs" / ("dats-release-%d.tgz" % receipt["at"])
            archive_path.parent.mkdir(parents=True, exist_ok=True)
            file_count = build_archive(root, archive_path, include_glb=args.include_glb)
            receipt["steps"].append({"operation": "pack", "files": file_count, "bytes": archive_path.stat().st_size, "includeGlb": args.include_glb})

            remote_dir = "/tmp/dats-release-%d" % receipt["at"]
            sftp = client.open_sftp()
            try:
                sftp.put(str(archive_path), remote_dir + ".tgz")
            finally:
                sftp.close()
            receipt["steps"].append({"operation": "upload", "target": remote_dir + ".tgz"})

            command = (
                "set -e; "
                "rm -rf %s; mkdir -p %s; "
                "tar -xzf %s.tgz -C %s; "
                "cd %s && bash deploy/install-ct105.sh %s; "
                "echo INSTALL_OK=1"
            ) % tuple(
                shlex.quote(value)
                for value in (remote_dir, remote_dir, remote_dir, remote_dir, remote_dir, remote_dir)
            )
            _, out, _ = client.exec_command(command, timeout=300)
            output = out.read().decode("utf-8", "replace")
            status = out.channel.recv_exit_status()
            receipt["steps"].append({"operation": "install", "exitStatus": status, "tail": output[-1500:]})
            if status != 0 or "INSTALL_OK=1" not in output:
                raise RuntimeError("Instalasi CT105 gagal; service tidak dinyalakan.")

            _, out, _ = client.exec_command(
                "test -f /opt/dats-command-center/.env.local && echo ENV_PRESENT=1 || echo ENV_PRESENT=0",
                timeout=20,
            )
            env_present = "ENV_PRESENT=1" in out.read().decode()
            receipt["steps"].append({"operation": "env_check", "present": env_present})
            if not env_present:
                receipt["nextStep"] = (
                    "Tulis /opt/dats-command-center/.env.local (chmod 600) berisi DATS_HOST=<IP-Tailscale-CT105>, "
                    "DATS_AUTH_USER, DATS_AUTH_PASSWORD_HASH, lalu jalankan: systemctl restart dats-command-center"
                )
        receipt["ok"] = True
    except Exception as exc:
        receipt["ok"] = False
        receipt["error"] = (type(exc).__name__ + ": " + str(exc))[:300]
    finally:
        client.close()

    target = Path(args.receipt)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(receipt))
    return 0 if receipt.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
