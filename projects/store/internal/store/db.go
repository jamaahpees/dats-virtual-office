// Package store manages SQLite persistence, connection pooling, and migrations.
//
// We use modernc.org/sqlite: a 100% pure-Go SQLite driver that compiles without
// CGO. This keeps cross-compilation from Windows to Linux trivial (`GOOS=linux go build`).
package store

import (
	"context"
	"database/sql"
	"embed"
	"fmt"
	"io/fs"
	"log/slog"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"

	_ "modernc.org/sqlite" // register "sqlite" driver
)

//go:embed migrations/*.sql
var migrationFS embed.FS

// DB wraps *sql.DB with a single shared mutex for writes. While SQLite in WAL
// mode supports unlimited concurrent readers, only ONE writer may touch the DB
// at a time. Serializing writes in the Go layer avoids `SQLITE_BUSY` errors
// under burst loads.
type DB struct {
	*sql.DB
	writeMu sync.Mutex
}

// Open initializes the SQLite database at path with production-safe PRAGMAs:
//   - WAL journal mode: concurrent reads while writing, much faster fsyncs
//   - busy_timeout=5000: wait up to 5s before failing on locks
//   - foreign_keys=ON: relational integrity enforced
//   - synchronous=NORMAL: safe in WAL mode, skips redundant fsyncs
//
// It creates parent directories if missing and runs any unapplied migrations.
func Open(ctx context.Context, path string) (*DB, error) {
	if path != ":memory:" {
		dir := filepath.Dir(path)
		if err := os.MkdirAll(dir, 0755); err != nil {
			return nil, fmt.Errorf("create db dir %q: %w", dir, err)
		}
	}

	dsn := dsnFor(path)
	sqlDB, err := sql.Open("sqlite", dsn)
	if err != nil {
		return nil, fmt.Errorf("open sqlite %q: %w", path, err)
	}

	// SQLite connection pool tuning:
	// A single writer connection avoids thread contention on the file lock,
	// while multiple read connections can proceed in parallel under WAL.
	sqlDB.SetMaxOpenConns(16)
	sqlDB.SetMaxIdleConns(4)
	sqlDB.SetConnMaxLifetime(1 * time.Hour)

	db := &DB{DB: sqlDB}

	// Ping with context to fail early on permission or disk issues.
	pingCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	if err := db.PingContext(pingCtx); err != nil {
		_ = db.Close()
		return nil, fmt.Errorf("ping sqlite: %w", err)
	}

	if err := db.applyPragmas(ctx); err != nil {
		_ = db.Close()
		return nil, fmt.Errorf("apply pragmas: %w", err)
	}

	if err := db.Migrate(ctx); err != nil {
		_ = db.Close()
		return nil, fmt.Errorf("run migrations: %w", err)
	}

	return db, nil
}

// dsnFor constructs a SQLite connection string with all recommended options.
func dsnFor(path string) string {
	if path == ":memory:" {
		return "file::memory:?cache=shared"
	}
	// modernc accepts URI parameters
	return fmt.Sprintf("file:%s?_pragma=busy_timeout(5000)&_pragma=foreign_keys(1)", filepath.ToSlash(path))
}

func (db *DB) applyPragmas(ctx context.Context) error {
	pragmas := []string{
		"PRAGMA journal_mode = WAL;",
		"PRAGMA synchronous = NORMAL;",
		"PRAGMA temp_store = MEMORY;",
		"PRAGMA cache_size = -64000;", // 64MB cache
		"PRAGMA foreign_keys = ON;",
	}
	for _, p := range pragmas {
		if _, err := db.ExecContext(ctx, p); err != nil {
			return fmt.Errorf("exec %q: %w", p, err)
		}
	}
	return nil
}

// WithWrite runs fn under the write lock. Call this for multi-statement
// mutations or anytime you want guaranteed serialization.
func (db *DB) WithWrite(ctx context.Context, fn func(tx *sql.Tx) error) error {
	db.writeMu.Lock()
	defer db.writeMu.Unlock()

	tx, err := db.BeginTx(ctx, &sql.TxOptions{})
	if err != nil {
		return fmt.Errorf("begin tx: %w", err)
	}
	defer func() {
		_ = tx.Rollback() // no-op if committed
	}()

	if err := fn(tx); err != nil {
		return err
	}
	if err := tx.Commit(); err != nil {
		return fmt.Errorf("commit tx: %w", err)
	}
	return nil
}

// Migrate applies all *.sql files from the embedded migrations/ directory in
// alphabetical order. Migrations already recorded in `schema_migrations` are
// skipped. Every migration runs inside a transaction.
func (db *DB) Migrate(ctx context.Context) error {
	db.writeMu.Lock()
	defer db.writeMu.Unlock()

	// Ensure migration tracking table exists.
	const initSQL = `
		CREATE TABLE IF NOT EXISTS schema_migrations (
			version    TEXT PRIMARY KEY,
			applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
		);
	`
	if _, err := db.ExecContext(ctx, initSQL); err != nil {
		return fmt.Errorf("create schema_migrations: %w", err)
	}

	files, err := fs.Glob(migrationFS, "migrations/*.sql")
	if err != nil {
		return fmt.Errorf("list migrations: %w", err)
	}
	sort.Strings(files)

	for _, file := range files {
		version := filepath.Base(file)

		var exists int
		err := db.QueryRowContext(ctx, "SELECT 1 FROM schema_migrations WHERE version = ?", version).Scan(&exists)
		if err != nil && err != sql.ErrNoRows {
			return fmt.Errorf("check migration %s: %w", version, err)
		}
		if exists == 1 {
			continue // already applied
		}

		slog.Info("applying migration", "version", version)
		content, err := migrationFS.ReadFile(file)
		if err != nil {
			return fmt.Errorf("read migration %s: %w", version, err)
		}

		tx, err := db.BeginTx(ctx, nil)
		if err != nil {
			return fmt.Errorf("begin migration tx: %w", err)
		}

		// Split on semicolons for clean execution, skipping empty chunks.
		for _, stmt := range strings.Split(string(content), ";") {
			stmt = strings.TrimSpace(stmt)
			if stmt == "" {
				continue
			}
			if _, err := tx.ExecContext(ctx, stmt); err != nil {
				_ = tx.Rollback()
				return fmt.Errorf("exec in %s: %w (stmt: %s)", version, err, stmt)
			}
		}

		if _, err := tx.ExecContext(ctx, "INSERT INTO schema_migrations (version) VALUES (?)", version); err != nil {
			_ = tx.Rollback()
			return fmt.Errorf("record migration %s: %w", version, err)
		}

		if err := tx.Commit(); err != nil {
			return fmt.Errorf("commit migration %s: %w", version, err)
		}
	}
	return nil
}
