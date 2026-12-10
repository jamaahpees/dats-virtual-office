"""Opt-in native Kanban database canary; no dispatcher, workers or model calls."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading

PINNED_REVISION = "d3b25b52ad1318c526bdb259b600eeca3d5f38e6"


def within(path, root):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except (ValueError, TypeError):
        return False


@contextlib.contextmanager
def isolated_environment(root):
    """Set all storage roots BEFORE importing any Hermes module."""
    before = dict(os.environ)
    try:
        kept = {k: v for k, v in before.items() if k in {"PATH", "SYSTEMROOT", "WINDIR", "COMSPEC"}}
        os.environ.clear()
        os.environ.update(kept)
        for key, suffix in {
            "HERMES_HOME": "hermes", "HERMES_KANBAN_HOME": "kanban",
            "HOME": "home", "USERPROFILE": "home", "XDG_CONFIG_HOME": "config",
            "XDG_CACHE_HOME": "cache", "XDG_DATA_HOME": "data",
            "TMPDIR": "tmp", "TEMP": "tmp", "TMP": "tmp",
        }.items():
            directory = Path(root) / suffix
            directory.mkdir(mode=0o700, exist_ok=True)
            os.environ[key] = str(directory)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        yield
    finally:
        os.environ.clear()
        os.environ.update(before)


def install_safety_audit(root):
    """Irreversible process-local fence; use this program in its own process."""
    writes = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def audit(event, args):
        if event in {"subprocess.Popen", "os.system", "os.posix_spawn", "socket.connect", "socket.bind"}:
            raise PermissionError("Canary forbids network and child processes")
        if event == "sqlite3.connect" and (not args or not within(args[0], root)):
            raise PermissionError("Canary database must be inside its temporary root")
        if event == "open":
            path, mode, flags = args
            if isinstance(path, (str, bytes, os.PathLike)) and (
                isinstance(mode, str) and any(c in mode for c in "wax+")
                or isinstance(flags, int) and flags & writes
            ) and not within(path, root):
                raise PermissionError("Canary file writes must remain temporary")
        if event in {"os.mkdir", "os.remove", "os.rmdir", "os.rename", "os.chmod", "os.truncate"}:
            paths = args[:2] if event == "os.rename" else args[:1]
            if any(isinstance(p, (str, bytes, os.PathLike)) and not within(p, root) for p in paths):
                raise PermissionError("Canary filesystem mutation must remain temporary")

    sys.addaudithook(audit)


def source_revision(source):
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, check=True,
                            capture_output=True, text=True, timeout=10)
    revision = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid native source revision")
    return revision


def exercise_protocol(kanban, connect, root):
    """Run only database transitions; fixtures may exercise this separately."""
    board = "dats-protocol-canary"
    checks = []
    hooks_suppressed = []
    kanban._fire_task_hook = lambda *args, **kwargs: hooks_suppressed.append(args[0])
    kanban._fire_kanban_lifecycle_hook = lambda *args, **kwargs: hooks_suppressed.append(args[0])
    db_path = Path(kanban.kanban_db_path(board=board)).resolve()
    if not within(db_path, root) or db_path.exists():
        raise PermissionError("Canary requires a new isolated board")
    kanban.create_board(board, name="DATS isolated protocol canary")

    def open_connection():
        conn = connect(board=board)
        for _, _, file in conn.execute("PRAGMA database_list").fetchall():
            if file and not within(file, root):
                conn.close()
                raise PermissionError("Native connection escaped canary storage")
        return conn

    with contextlib.closing(open_connection()) as conn:
        parent = kanban.create_task(conn, title="Protocol parent only", created_by="dats-canary",
                                   initial_status="blocked", workspace_kind="scratch",
                                   project_id="", skills=[], max_retries=1, board=board,
                                   idempotency_key="dats-canary-parent")
        repeated = kanban.create_task(conn, title="Protocol parent only", created_by="dats-canary",
                                     initial_status="blocked", workspace_kind="scratch",
                                     project_id="", skills=[], max_retries=1, board=board,
                                     idempotency_key="dats-canary-parent")
        assert parent == repeated
        assert kanban.get_task(conn, parent).status == "blocked"
        checks.append("new_blocked_task_and_sequential_idempotency")
        child = kanban.create_task(conn, title="Protocol child only", created_by="dats-canary",
                                  initial_status="blocked", workspace_kind="scratch", project_id="",
                                  skills=[], max_retries=1, board=board, parents=[parent])
        assert kanban.unblock_task(conn, child) is True
        assert kanban.get_task(conn, child).status == "todo"
        assert kanban.claim_task(conn, child, claimer="canary-invalid-parent") is None
        assert kanban.recompute_ready(conn) == 0
        checks.append("unresolved_parent_blocks_child_claim")
        assert kanban.get_task(conn, parent).status == "blocked"
        assert kanban.unblock_task(conn, parent) is True
        assert kanban.get_task(conn, parent).status == "ready"
        kanban.recompute_ready(conn)
        checks.append("explicit_unblock_then_recompute")

        barrier = threading.Barrier(2)
        winners, errors = [], []

        def compete(name):
            try:
                with contextlib.closing(open_connection()) as competing:
                    barrier.wait(timeout=5)
                    winners.append(kanban.claim_task(competing, parent, ttl_seconds=30, claimer=name))
            except Exception as error:
                errors.append(type(error).__name__)

        workers = [threading.Thread(target=compete, args=("canary-claim-" + str(i),)) for i in range(2)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=10)
        assert not any(worker.is_alive() for worker in workers)
        assert not errors and len(winners) == 2
        claimed = [value for value in winners if value is not None]
        assert len(claimed) == 1 and claimed[0].status == "running"
        run_id = claimed[0].current_run_id
        assert isinstance(run_id, int) and run_id > 0
        checks.append("two_connection_claim_cas_single_winner")
        assert kanban.complete_task(conn, parent, result="Stale claim must be rejected",
                                    expected_run_id=run_id + 100000, fire_lifecycle_hook=False) is False
        assert kanban.get_task(conn, parent).status == "running"
        checks.append("stale_run_completion_rejected")
        assert kanban.complete_task(conn, parent, result="Isolated database protocol checked",
                                    expected_run_id=run_id, fire_lifecycle_hook=False) is True
        assert kanban.get_task(conn, parent).status == "done"
        assert kanban.get_task(conn, child).status == "ready"
        checks.append("owner_completion_promotes_child")
        second = kanban.claim_task(conn, child, ttl_seconds=30, claimer="canary-child")
        assert second is not None
        assert kanban.complete_task(conn, child, result="Child database protocol checked",
                                    expected_run_id=second.current_run_id, fire_lifecycle_hook=False) is True
        assert kanban.get_task(conn, child).status == "done"
        assert conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM task_runs").fetchone()[0] == 2
        checks.append("two_terminal_tasks_two_native_run_records")
    return {"checks": checks, "lifecycleHooksSuppressed": len(hooks_suppressed),
            "tasksCreated": 2, "modelRequests": 0, "workersStarted": 0,
            "dispatcherStarted": False, "sharedBoardTouched": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--expected-revision", default=PINNED_REVISION)
    parser.add_argument("--execute-isolated", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute_isolated:
        parser.error("Explicit --execute-isolated is required")
    if sys.flags.optimize:
        parser.error("Optimized Python would remove protocol assertions")
    if not re.fullmatch(r"[0-9a-f]{40}", args.expected_revision):
        parser.error("Expected revision must be a full commit hash")
    source = args.source.resolve(strict=True)
    native_file = source / "hermes_cli" / "kanban_db.py"
    if not native_file.is_file() or native_file.is_symlink():
        raise ValueError("Native source module is unavailable")
    revision = source_revision(source)
    if revision != args.expected_revision:
        raise ValueError("Native source revision differs from the pinned contract")
    module_hash = hashlib.sha256(native_file.read_bytes()).hexdigest()
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="dats-native-kanban-canary-") as directory:
        with isolated_environment(directory):
            install_safety_audit(directory)
            sys.path.insert(0, str(source))
            kanban = importlib.import_module("hermes_cli.kanban_db")
            connect = importlib.import_module("hermes_cli.kanban_db_connect").connect
            result = exercise_protocol(kanban, connect, directory)
    print(json.dumps({"schemaVersion": 1, "status": "passed", "nativeProtocolProbed": True,
                      "nativeRevision": revision, "kanbanModuleSha256": module_hash,
                      "temporaryRootRemoved": True, "queueOwner": "legacy-dats",
                      "nativeCutoverComplete": False, **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        # Never print environment, source snippets, exception payloads or credentials.
        print(json.dumps({"status": "failed", "errorType": type(error).__name__,
                          "nativeCutoverComplete": False}), file=sys.stderr)
        raise SystemExit(1)
