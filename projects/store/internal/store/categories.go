package store

import (
	"context"
	"database/sql"

	"store.hanzserver.online/internal/domain"
)

// CategoryRepo handles category persistence.
type CategoryRepo struct {
	db *DB
}

func NewCategoryRepo(db *DB) *CategoryRepo { return &CategoryRepo{db: db} }

func scanCategory(s interface{ Scan(dest ...any) error }) (domain.Category, error) {
	var c domain.Category
	err := s.Scan(&c.ID, &c.Slug, &c.Name, &c.Description, &c.SortOrder, &c.CreatedAt)
	return c, err
}

const categoryColumns = `id, slug, name, description, sort_order, created_at`

func (r *CategoryRepo) List(ctx context.Context) ([]domain.Category, error) {
	rows, err := r.db.QueryContext(ctx,
		`SELECT `+categoryColumns+` FROM categories ORDER BY sort_order ASC, name ASC`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Category
	for rows.Next() {
		c, err := scanCategory(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, c)
	}
	return out, rows.Err()
}

func (r *CategoryRepo) GetBySlug(ctx context.Context, slug string) (domain.Category, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+categoryColumns+` FROM categories WHERE slug = ?`, slug)
	c, err := scanCategory(row)
	if err == sql.ErrNoRows {
		return c, domain.ErrProductNotFound
	}
	return c, err
}

func (r *CategoryRepo) GetByID(ctx context.Context, id int64) (domain.Category, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+categoryColumns+` FROM categories WHERE id = ?`, id)
	c, err := scanCategory(row)
	if err == sql.ErrNoRows {
		return c, domain.ErrProductNotFound
	}
	return c, err
}

func (r *CategoryRepo) Create(ctx context.Context, c domain.Category) (domain.Category, error) {
	res, err := r.db.ExecContext(ctx,
		`INSERT INTO categories (slug, name, description, sort_order) VALUES (?,?,?,?)`,
		c.Slug, c.Name, c.Description, c.SortOrder)
	if err != nil {
		return c, err
	}
	id, err := res.LastInsertId()
	if err != nil {
		return c, err
	}
	return r.GetByID(ctx, id)
}

func (r *CategoryRepo) Delete(ctx context.Context, id int64) error {
	_, err := r.db.ExecContext(ctx, `DELETE FROM categories WHERE id = ?`, id)
	return err
}
