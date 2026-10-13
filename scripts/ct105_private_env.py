"""Set the Office loopback bind and its single Cloudflare hostname atomically."""
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit


PRIVATE_KEYS = {"DATS_HOST", "DATS_PORT", "DATS_PUBLIC_ORIGIN", "DATS_PUBLIC_ORIGINS", "DATS_AUTH_TOTP_ENABLED"}
REQUIRED_KEYS = {"DATS_AUTH_USER", "DATS_AUTH_PASSWORD_HASH"}
LOOPBACK = "127.0.0.1"


def configure(path, public_origin):
    path = Path(path)
    parsed = urlsplit(public_origin)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise ValueError("Public origin must be an https origin without path, query, or credentials")
    if parsed.port not in (None, 443):
        raise ValueError("Public origin must use the standard HTTPS port")
    if path.is_symlink() or not path.is_file():
        raise ValueError("Environment file must be a regular file")

    metadata = path.stat()
    if os.name == "posix" and metadata.st_mode & 0o077:
        raise ValueError("Environment file permissions must be 600 or stricter")
    original = path.read_text(encoding="utf-8")
    lines = original.splitlines()
    present = {}
    retained = []
    for line in lines:
        key, separator, value = line.partition("=")
        if separator and key in PRIVATE_KEYS:
            continue
        retained.append(line)
        if separator:
            present[key] = value.strip()
    missing = sorted(key for key in REQUIRED_KEYS if not present.get(key))
    if missing:
        raise ValueError("Commander password and username must remain configured")

    updated = "\n".join(retained + [f"DATS_HOST={LOOPBACK}", "DATS_PORT=12801", f"DATS_PUBLIC_ORIGINS=https://{parsed.hostname.lower()}", "DATS_AUTH_TOTP_ENABLED=false"]) + "\n"
    fd, temporary = tempfile.mkstemp(prefix=".env.local.", dir=path.parent)
    try:
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            os.chown(temporary, metadata.st_uid, metadata.st_gid)
        os.replace(temporary, path)
        if os.name == "posix":
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: ct105_private_env.py ENV_FILE PUBLIC_HTTPS_ORIGIN")
    try:
        configure(sys.argv[1], sys.argv[2])
    except (OSError, ValueError) as error:
        print(type(error).__name__ + ": " + str(error), file=sys.stderr)
        raise SystemExit(1)
    print("Loopback bind configured; Commander credentials preserved; TOTP disabled; one HTTPS origin allowed.")
