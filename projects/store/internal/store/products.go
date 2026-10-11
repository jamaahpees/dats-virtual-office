// Package store — product repository implementation.
package store

import (
	"context"
	"database/sql"
	"fmt"

	"store.hanzserver.online/internal/domain"
)

// ProductRepo handles product persistence.
type ProductRepo struct {
	db *DB
}

func NewProductRepo(db *DB) *ProductRepo { return &ProductRepo{db: db} }

// scanProduct maps a database row to a domain Product.
func scanProduct(s interface{ Scan(dest ...any) error }) (domain.Product, error) {
	var p domain.Product
	var catID sql.NullInt64
	var isActive, isFeatured int
	err := s.Scan(
		&p.ID, &p.Slug, &p.Title, &p.Description, &p.CoverURL,
		&p.PriceCents, &p.OriginalPriceCents,
		&p.FilePath, &p.FileSizeBytes, &p.FileName,
		&catID, &isFeatured, &isActive, &p.Stock,
		&p.MaxDownloads, &p.DownloadExpiryHours,
		&p.CreatedAt, &p.UpdatedAt,
	)
	if err != nil {
		return p, err
	}
	if catID.Valid {
		id := catID.Int64
		p.CategoryID = &id
	}
	p.IsActive = isActive == 1
	p.IsFeatured = isFeatured == 1
	return p, nil
}

const productColumns = `id, slug, title, description, cover_url, price_cents, original_price_cents,
	file_path, file_size_bytes, file_name, category_id, is_featured, is_active, stock,
	max_downloads, download_expiry_hours, created_at, updated_at`

func (r *ProductRepo) GetByID(ctx context.Context, id int64) (domain.Product, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+productColumns+` FROM products WHERE id = ?`, id)
	p, err := scanProduct(row)
	if err == sql.ErrNoRows {
		return p, domain.ErrProductNotFound
	}
	return p, err
}

func (r *ProductRepo) GetBySlug(ctx context.Context, slug string) (domain.Product, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+productColumns+` FROM products WHERE slug = ?`, slug)
	p, err := scanProduct(row)
	if err == sql.ErrNoRows {
		return p, domain.ErrProductNotFound
	}
	return p, err
}

// ProductFilter narrows catalog listings.
type ProductFilter struct {
	Query      string
	CategoryID *int64
	Sort       string // 'newest' | 'price_asc' | 'price_desc' | 'featured'
	Page       int
	PerPage    int
}

func (f ProductFilter) offset() int {
	if f.Page < 1 {
		f.Page = 1
	}
	return (f.Page - 1) * f.PerPage
}

// List returns active, customer-visible products matching the filter.
func (r *ProductRepo) List(ctx context.Context, f ProductFilter) ([]domain.Product, error) {
	if f.PerPage <= 0 {
		f.PerPage = 12
	}
	q := `SELECT ` + productColumns + ` FROM products WHERE is_active = 1`
	args := []any{}
	if f.Query != "" {
		q += ` AND (title LIKE ? OR description LIKE ?)`
		args = append(args, "%"+f.Query+"%", "%"+f.Query+"%")
	}
	if f.CategoryID != nil {
		q += ` AND category_id = ?`
		args = append(args, *f.CategoryID)
	}
	switch f.Sort {
	case "price_asc":
		q += ` ORDER BY price_cents ASC`
	case "price_desc":
		q += ` ORDER BY price_cents DESC`
	case "featured":
		q += ` ORDER BY is_featured DESC, created_at DESC`
	default:
		q += ` ORDER BY created_at DESC`
	}
	q += ` LIMIT ? OFFSET ?`
	args = append(args, f.PerPage, f.offset())

	rows, err := r.db.QueryContext(ctx, q, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Product
	for rows.Next() {
		p, err := scanProduct(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// Count returns the number of products matching the filter (for pagination).
func (r *ProductRepo) Count(ctx context.Context, f ProductFilter) (int, error) {
	q := `SELECT COUNT(*) FROM products WHERE is_active = 1`
	args := []any{}
	if f.Query != "" {
		q += ` AND (title LIKE ? OR description LIKE ?)`
		args = append(args, "%"+f.Query+"%", "%"+f.Query+"%")
	}
	if f.CategoryID != nil {
		q += ` AND category_id = ?`
		args = append(args, *f.CategoryID)
	}
	var n int
	err := r.db.QueryRowContext(ctx, q, args...).Scan(&n)
	return n, err
}

// ListFeatured returns products flagged for the homepage hero.
func (r *ProductRepo) ListFeatured(ctx context.Context, limit int) ([]domain.Product, error) {
	if limit <= 0 {
		limit = 6
	}
	rows, err := r.db.QueryContext(ctx,
		`SELECT `+productColumns+` FROM products WHERE is_active = 1 AND is_featured = 1
		 ORDER BY created_at DESC LIMIT ?`, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Product
	for rows.Next() {
		p, err := scanProduct(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// ListAll returns every product including inactive ones (admin view).
func (r *ProductRepo) ListAll(ctx context.Context, page, perPage int) ([]domain.Product, error) {
	if perPage <= 0 {
		perPage = 20
	}
	if page < 1 {
		page = 1
	}
	offset := (page - 1) * perPage
	rows, err := r.db.QueryContext(ctx,
		`SELECT `+productColumns+` FROM products ORDER BY created_at DESC LIMIT ? OFFSET ?`,
		perPage, offset)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Product
	for rows.Next() {
		p, err := scanProduct(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// Create inserts a new product.
func (r *ProductRepo) Create(ctx context.Context, p domain.Product) (domain.Product, error) {
	res, err := r.db.ExecContext(ctx, `
		INSERT INTO products (slug, title, description, cover_url, price_cents, original_price_cents,
			file_path, file_size_bytes, file_name, category_id,
			is_featured, is_active, stock, max_downloads, download_expiry_hours)
		VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
		p.Slug, p.Title, p.Description, p.CoverURL, p.PriceCents, p.OriginalPriceCents,
		p.FilePath, p.FileSizeBytes, p.FileName, nullableInt64(p.CategoryID),
		boolToInt(p.IsFeatured), boolToInt(p.IsActive), p.Stock, p.MaxDownloads, p.DownloadExpiryHours,
	)
	if err != nil {
		return p, fmt.Errorf("insert product: %w", err)
	}
	id, err := res.LastInsertId()
	if err != nil {
		return p, err
	}
	return r.GetByID(ctx, id)
}

// Update overwrites an existing product by ID.
func (r *ProductRepo) Update(ctx context.Context, p domain.Product) (domain.Product, error) {
	_, err := r.db.ExecContext(ctx, `
		UPDATE products SET
			slug=?, title=?, description=?, cover_url=?, price_cents=?, original_price_cents=?,
			file_path=?, file_size_bytes=?, file_name=?, category_id=?,
			is_featured=?, is_active=?, stock=?, max_downloads=?, download_expiry_hours=?,
			updated_at=CURRENT_TIMESTAMP
		WHERE id=?`,
		p.Slug, p.Title, p.Description, p.CoverURL, p.PriceCents, p.OriginalPriceCents,
		p.FilePath, p.FileSizeBytes, p.FileName, nullableInt64(p.CategoryID),
		boolToInt(p.IsFeatured), boolToInt(p.IsActive), p.Stock, p.MaxDownloads, p.DownloadExpiryHours,
		p.ID,
	)
	if err != nil {
		return p, fmt.Errorf("update product: %w", err)
	}
	return r.GetByID(ctx, p.ID)
}

// Delete removes a product permanently.
func (r *ProductRepo) Delete(ctx context.Context, id int64) error {
	_, err := r.db.ExecContext(ctx, `DELETE FROM products WHERE id = ?`, id)
	return err
}

// DecrementStock lowers the stock by qty. Stock -1 means unlimited (no-op).
func (r *ProductRepo) DecrementStock(ctx context.Context, productID int64, qty int) error {
	res, err := r.db.ExecContext(ctx, `
		UPDATE products
		SET stock = stock - ?, updated_at = CURRENT_TIMESTAMP
		WHERE id = ? AND stock > 0`, qty, productID)
	if err != nil {
		return err
	}
	n, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if n == 0 {
		return domain.ErrProductOutOfStock
	}
	return nil
}

// --- helpers -----------------------------------------------------------------

func nullableInt64(p *int64) any {
	if p == nil {
		return nil
	}
	return *p
}

func boolToInt(b bool) int {
	if b {
		return 1
	}
	return 0
}
