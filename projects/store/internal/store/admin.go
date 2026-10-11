package store

import (
	"context"
	"database/sql"

	"store.hanzserver.online/internal/domain"
)

// AdminRepo handles admin account persistence.
type AdminRepo struct {
	db *DB
}

func NewAdminRepo(db *DB) *AdminRepo { return &AdminRepo{db: db} }

func scanAdmin(s interface{ Scan(dest ...any) error }) (domain.Admin, error) {
	var a domain.Admin
	var lastLogin sql.NullTime
	var role string
	var isActive int
	err := s.Scan(&a.ID, &a.Email, &a.PasswordHash, &a.Name, &role, &isActive, &lastLogin,
		&a.CreatedAt, &a.UpdatedAt)
	if err != nil {
		return a, err
	}
	a.Role = domain.Role(role)
	a.IsActive = isActive == 1
	if lastLogin.Valid {
		t := lastLogin.Time
		a.LastLoginAt = &t
	}
	return a, nil
}

const adminColumns = `id, email, password_hash, name, role, is_active, last_login_at, created_at, updated_at`

func (r *AdminRepo) GetByEmail(ctx context.Context, email string) (domain.Admin, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+adminColumns+` FROM admins WHERE email = ?`, domain.CleanEmail(email))
	a, err := scanAdmin(row)
	if err == sql.ErrNoRows {
		return a, domain.ErrAdminNotFound
	}
	return a, err
}

func (r *AdminRepo) GetByID(ctx context.Context, id int64) (domain.Admin, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+adminColumns+` FROM admins WHERE id = ?`, id)
	a, err := scanAdmin(row)
	if err == sql.ErrNoRows {
		return a, domain.ErrAdminNotFound
	}
	return a, err
}

func (r *AdminRepo) List(ctx context.Context) ([]domain.Admin, error) {
	rows, err := r.db.QueryContext(ctx, `SELECT `+adminColumns+` FROM admins ORDER BY created_at ASC`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Admin
	for rows.Next() {
		a, err := scanAdmin(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, a)
	}
	return out, rows.Err()
}

func (r *AdminRepo) Create(ctx context.Context, email, passwordHash, name string, role domain.Role) error {
	_, err := r.db.ExecContext(ctx,
		`INSERT INTO admins (email, password_hash, name, role) VALUES (?,?,?,?)`,
		domain.CleanEmail(email), passwordHash, name, string(role))
	return err
}

func (r *AdminRepo) UpdatePassword(ctx context.Context, id int64, passwordHash string) error {
	_, err := r.db.ExecContext(ctx,
		`UPDATE admins SET password_hash = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?`,
		passwordHash, id)
	return err
}

func (r *AdminRepo) UpdateLastLogin(ctx context.Context, id int64) error {
	_, err := r.db.ExecContext(ctx,
		`UPDATE admins SET last_login_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE id = ?`, id)
	return err
}

func (r *AdminRepo) Delete(ctx context.Context, id int64) error {
	_, err := r.db.ExecContext(ctx, `DELETE FROM admins WHERE id = ?`, id)
	return err
}

func (r *AdminRepo) Count(ctx context.Context) (int, error) {
	var n int
	err := r.db.QueryRowContext(ctx, `SELECT COUNT(*) FROM admins`).Scan(&n)
	return n, err
}
