"""Local fixtures validate the canary harness, not a native Hermes installation."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts" / "hermes-kanban-canary.py"
spec = importlib.util.spec_from_file_location("hermes_kanban_canary", SOURCE)
canary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(canary)


class FixtureKanban:
    """Small SQLite protocol double; never presented as native Hermes proof."""
    def __init__(self, root):
        self.path = Path(root) / "fixture-board.sqlite"

    def kanban_db_path(self, board=None):
        return self.path

    def create_board(self, board, **kwargs):
        with contextlib.closing(self.connect()) as conn:
            conn.executescript("""CREATE TABLE tasks(id INTEGER PRIMARY KEY,title TEXT,status TEXT,
                current_run_id INTEGER,idem TEXT); CREATE TABLE links(parent INTEGER,child INTEGER);
                CREATE TABLE task_runs(id INTEGER PRIMARY KEY,task INTEGER,outcome TEXT);""")

    def connect(self, board=None):
        conn = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def create_task(self, conn, title, initial_status, parents=(), idempotency_key=None, **kwargs):
        assert initial_status == "blocked"
        prior = conn.execute("SELECT id FROM tasks WHERE idem=?", (idempotency_key,)).fetchone()
        if idempotency_key and prior:
            return prior[0]
        task = conn.execute("INSERT INTO tasks(title,status,idem) VALUES(?,'blocked',?)",
                            (title, idempotency_key)).lastrowid
        for parent in parents:
            conn.execute("INSERT INTO links VALUES(?,?)", (parent, task))
        return task

    def get_task(self, conn, task):
        row = conn.execute("SELECT * FROM tasks WHERE id=?", (task,)).fetchone()
        return types.SimpleNamespace(**dict(row)) if row else None

    def parents_done(self, conn, task):
        return not conn.execute("SELECT 1 FROM links JOIN tasks ON tasks.id=links.parent "
                                "WHERE child=? AND status!='done'", (task,)).fetchone()

    def unblock_task(self, conn, task):
        return conn.execute("UPDATE tasks SET status=? WHERE id=? AND status='blocked'",
                            ("ready" if self.parents_done(conn, task) else "todo", task)).rowcount == 1

    def recompute_ready(self, conn):
        count = 0
        for row in conn.execute("SELECT id FROM tasks WHERE status='todo'").fetchall():
            if self.parents_done(conn, row[0]):
                count += conn.execute("UPDATE tasks SET status='ready' WHERE id=?", (row[0],)).rowcount
        return count

    def claim_task(self, conn, task, **kwargs):
        conn.execute("BEGIN IMMEDIATE")
        try:
            if not self.parents_done(conn, task):
                conn.execute("COMMIT")
                return None
            updated = conn.execute("UPDATE tasks SET status='running' WHERE id=? AND status='ready'",
                                   (task,)).rowcount
            if not updated:
                conn.execute("COMMIT")
                return None
            run = conn.execute("INSERT INTO task_runs(task) VALUES(?)", (task,)).lastrowid
            conn.execute("UPDATE tasks SET current_run_id=? WHERE id=?", (run, task))
            conn.execute("COMMIT")
            self._fire_task_hook("kanban_task_claimed")
            return self.get_task(conn, task)
        except Exception:
            conn.execute("ROLLBACK")
            raise

    def complete_task(self, conn, task, result, expected_run_id, fire_lifecycle_hook):
        assert result and not fire_lifecycle_hook
        changed = conn.execute("UPDATE tasks SET status='done' WHERE id=? AND status='running' "
                               "AND current_run_id=?", (task, expected_run_id)).rowcount
        if changed:
            conn.execute("UPDATE task_runs SET outcome='completed' WHERE id=?", (expected_run_id,))
            self.recompute_ready(conn)
        return bool(changed)


class CanaryTests(unittest.TestCase):
    def test_source_compiles_without_bytecode_output(self):
        compile(SOURCE.read_text(encoding="utf-8"), str(SOURCE), "exec")

    def test_path_fence_rejects_sibling_and_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            self.assertTrue(canary.within(root / "board.sqlite", root))
            self.assertFalse(canary.within(Path(directory) / "root-extra" / "db", root))
            self.assertFalse(canary.within(root / ".." / "outside", root))

    def test_environment_is_set_before_native_import_and_restored(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"HERMES_KANBAN_DB": "do-not-use", "HERMES_PROFILE": "production",
                                         "HERMES_NATIVE_CEO_API_KEY": "fixture-only"}):
                before = dict(os.environ)
                with canary.isolated_environment(directory):
                    for key in ["HERMES_KANBAN_DB", "HERMES_PROFILE", "HERMES_NATIVE_CEO_API_KEY"]:
                        self.assertNotIn(key, os.environ)
                    for key in ["HERMES_HOME", "HERMES_KANBAN_HOME", "HOME", "XDG_CACHE_HOME", "TEMP"]:
                        self.assertTrue(canary.within(os.environ[key], directory))
                        self.assertTrue(Path(os.environ[key]).is_dir())
                self.assertEqual(dict(os.environ), before)

    def test_protocol_fixture_checks_claim_fencing_and_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = FixtureKanban(directory)
            result = canary.exercise_protocol(fixture, fixture.connect, directory)
            self.assertEqual(len(result["checks"]), 7)
            self.assertEqual(result["tasksCreated"], 2)
            self.assertEqual(result["lifecycleHooksSuppressed"], 2)
            self.assertFalse(result["dispatcherStarted"])
            self.assertEqual(result["modelRequests"], 0)
            self.assertNotIn("nativeProtocolProbed", result)
            with contextlib.closing(fixture.connect()) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks WHERE status='done'").fetchone()[0], 2)

    def test_existing_or_external_database_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            root.mkdir()
            fixture = FixtureKanban(root)
            fixture.path.touch()
            with self.assertRaises(PermissionError):
                canary.exercise_protocol(fixture, fixture.connect, root)
            fixture.path = Path(directory) / "outside.sqlite"
            with self.assertRaises(PermissionError):
                canary.exercise_protocol(fixture, fixture.connect, root)
            self.assertFalse(fixture.path.exists())

    def test_connection_database_escape_is_rejected_before_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "root"
            root.mkdir()
            fixture = FixtureKanban(root)
            original = fixture.connect
            def escaped(board=None):
                conn = original(board=board)
                conn.execute("ATTACH DATABASE ? AS outside", (str(Path(directory) / "outside.sqlite"),))
                return conn
            with self.assertRaises(PermissionError):
                canary.exercise_protocol(fixture, escaped, root)
            with contextlib.closing(original()) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)

    def test_execution_requires_opt_in_and_pinned_source_revision(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                canary.main(["--source", "."])
        with tempfile.TemporaryDirectory() as directory:
            native = Path(directory) / "hermes_cli"
            native.mkdir()
            (native / "kanban_db.py").write_text("raise RuntimeError('must not be imported')\n")
            with patch.object(canary, "source_revision", return_value="a" * 40):
                with self.assertRaisesRegex(ValueError, "differs from the pinned contract"):
                    canary.main(["--source", directory, "--execute-isolated"])

    def test_audit_fences_write_database_process_and_network_in_child_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "isolated"
            root.mkdir()
            code = """
import runpy,sys,sqlite3,socket,subprocess,pathlib,json
m=runpy.run_path(sys.argv[1]); root=pathlib.Path(sys.argv[2]); outside=root.parent/'outside'
m['install_safety_audit'](root)
operations=[lambda:outside.write_text('blocked'),lambda:sqlite3.connect(str(outside)+'.sqlite'),
lambda:subprocess.run([sys.executable,'-c','pass']),lambda:socket.socket().connect(('127.0.0.1',1)),
lambda:outside.mkdir()]
checks=[]
for operation in operations:
 try: operation(); checks.append(False)
 except PermissionError: checks.append(True)
(root/'allowed').write_text('temporary')
print(json.dumps({'denied':checks,'temporaryWrite':(root/'allowed').read_text()=='temporary'}))
"""
            result = subprocess.run([sys.executable, "-B", "-c", code, str(SOURCE), str(root)],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, "Audit fixture child failed")
            payload = json.loads(result.stdout)
            self.assertEqual(payload["denied"], [True] * 5)
            self.assertTrue(payload["temporaryWrite"])
            self.assertFalse((Path(directory) / "outside").exists())
            self.assertFalse((Path(directory) / "outside.sqlite").exists())


if __name__ == "__main__":
    unittest.main()
