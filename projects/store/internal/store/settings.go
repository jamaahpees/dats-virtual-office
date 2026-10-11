package store

import (
	"context"
	"database/sql"
)

// SettingsRepo is a key-value store for runtime configuration editable from the
// admin panel (store name, banner text, maintenance flag, contact info...).
type SettingsRepo struct {
	db *DB
}

func NewSettingsRepo(db *DB) *SettingsRepo { return &SettingsRepo{db: db} }

// All returns every setting as a map.
func (r *SettingsRepo) All(ctx context.Context) (map[string]string, error) {
	rows, err := r.db.QueryContext(ctx, `SELECT key, value FROM settings`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	out := make(map[string]string)
	for rows.Next() {
		var k, v string
		if err := rows.Scan(&k, &v); err != nil {
			return nil, err
		}
		out[k] = v
	}
	return out, rows.Err()
}

// Get returns the value for key, or fallback when unset.
func (r *SettingsRepo) Get(ctx context.Context, key, fallback string) string {
	var v string
	err := r.db.QueryRowContext(ctx, `SELECT value FROM settings WHERE key = ?`, key).Scan(&v)
	if err == sql.ErrNoRows || err != nil {
		return fallback
	}
	return v
}

// Set upserts a single setting.
func (r *SettingsRepo) Set(ctx context.Context, key, value string, updatedBy *int64) error {
	_, err := r.db.ExecContext(ctx,
		`INSERT INTO settings (key, value, updated_by) VALUES (?,?,?)
		 ON CONFLICT(key) DO UPDATE SET value = excluded.value,
		                                updated_by = excluded.updated_by,
		                                updated_at = CURRENT_TIMESTAMP`,
		key, value, nullableInt64(updatedBy))
	return err
}

// SetMany upserts several settings in one transaction.
func (r *SettingsRepo) SetMany(ctx context.Context, values map[string]string, updatedBy *int64) error {
	return r.db.WithWrite(ctx, func(tx *sql.Tx) error {
		stmt, err := tx.PrepareContext(ctx,
			`INSERT INTO settings (key, value, updated_by) VALUES (?,?,?)
			 ON CONFLICT(key) DO UPDATE SET value = excluded.value,
			                                updated_by = excluded.updated_by,
			                                updated_at = CURRENT_TIMESTAMP`)
		if err != nil {
			return err
		}
		defer stmt.Close()

		for k, v := range values {
			if _, err := stmt.ExecContext(ctx, k, v, nullableInt64(updatedBy)); err != nil {
				return err
			}
		}
		return nil
	})
}
