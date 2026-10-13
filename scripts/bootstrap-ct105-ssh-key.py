"""Install the repository's ignored local SSH public key on the pinned CT105 host."""
import base64
import importlib.util
from pathlib import Path
import shlex
import sys
import uuid

APPROVAL = "BOOTSTRAP_DATS_CT105_SSH_KEY"


def load_deployer():
    path = Path(__file__).with_name("deploy-ct105.py")
    spec = importlib.util.spec_from_file_location("dats_deploy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def public_key_line(private_key_path, public_key_path):
    import paramiko
    private_path = Path(private_key_path)
    public_path = Path(public_key_path)
    if private_path.is_symlink() or public_path.is_symlink() or not private_path.is_file() or not public_path.is_file():
        raise ValueError("SSH private/public key harus berupa regular file")
    key = None
    for key_type in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey):
        try:
            key = key_type.from_private_key_file(str(private_path))
            break
        except paramiko.SSHException:
            continue
    if key is None:
        raise ValueError("SSH private key tidak dapat dibaca")
    fields = public_path.read_text(encoding="ascii").strip().split()
    if len(fields) < 2 or fields[0] != key.get_name():
        raise ValueError("Tipe SSH public key tidak cocok")
    try:
        public_blob = base64.b64decode(fields[1], validate=True)
    except ValueError as exc:
        raise ValueError("SSH public key tidak valid") from exc
    if public_blob != key.asbytes():
        raise ValueError("SSH public key tidak berpasangan dengan private key")
    return " ".join(fields)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--approval")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args()
    if args.approval != APPROVAL:
        parser.error("Exact Commander approval token required")

    root = Path(args.root).resolve()
    deployer = load_deployer()
    deployer.load_deploy_environment(root)
    key_path = deployer.os.environ.get("HERMES_SSH_KEY", "")
    if not key_path:
        raise RuntimeError("HERMES_SSH_KEY belum dikonfigurasi")
    private_path = Path(key_path)
    if not private_path.is_absolute():
        private_path = root / private_path
    public_path = Path(str(private_path) + ".pub")
    line = public_key_line(private_path, public_path)

    client, fingerprint = deployer.bridge().connect()
    temp_path = "/tmp/dats-ssh-key-" + uuid.uuid4().hex + ".pub"
    try:
        sftp = client.open_sftp()
        try:
            with sftp.file(temp_path, "w") as stream:
                stream.write(line + "\n")
            sftp.chmod(temp_path, 0o600)
        finally:
            sftp.close()

        auth_file = "/root/.ssh/authorized_keys"
        backup_file = "/root/.ssh/authorized_keys.dats-backup-" + uuid.uuid4().hex
        command = (
            "set -eu; trap 'rm -f " + shlex.quote(temp_path) + "' EXIT; "
            "install -d -o root -g root -m 700 /root/.ssh; "
            "test ! -L /root/.ssh/authorized_keys; "
            "touch " + shlex.quote(auth_file) + "; "
            "if grep -Fqx -f " + shlex.quote(temp_path) + " " + shlex.quote(auth_file) + "; then "
            "echo KEY_ALREADY_PRESENT=1; "
            "else cp -a " + shlex.quote(auth_file) + " " + shlex.quote(backup_file) + "; "
            "if [ -s " + shlex.quote(auth_file) + " ] && [ \"$(tail -c 1 " + shlex.quote(auth_file) + " | wc -l)\" -eq 0 ]; then printf '\\n' >> " + shlex.quote(auth_file) + "; fi; "
            "cat " + shlex.quote(temp_path) + " >> " + shlex.quote(auth_file) + "; "
            "chown root:root " + shlex.quote(auth_file) + "; chmod 600 " + shlex.quote(auth_file) + "; "
            "echo KEY_ADDED=1; echo BACKUP=" + shlex.quote(backup_file) + "; fi; "
            "rm -f " + shlex.quote(temp_path)
        )
        _, stdout, _ = client.exec_command(command, timeout=30)
        output = stdout.read().decode("utf-8", "replace")
        if stdout.channel.recv_exit_status() != 0 or not ("KEY_ADDED=1" in output or "KEY_ALREADY_PRESENT=1" in output):
            raise RuntimeError("CT105 menolak pemasangan public key")
    finally:
        client.close()

    verified, verified_fingerprint = deployer.bridge().connect()
    try:
        if verified._dats_authenticated_by != "publickey" or verified_fingerprint != fingerprint:
            raise RuntimeError("Verifikasi login ulang menggunakan SSH key gagal")
    finally:
        verified.close()
    print("SSH key terpasang dan terverifikasi pada host Tailscale CT105; private key tetap lokal.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        sys.exit(1)
