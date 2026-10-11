package store

import (
	"context"
	"database/sql"
	"fmt"
	"time"

	"store.hanzserver.online/internal/domain"
)

// NullTimeHelper converts a time.Time into sql.NullTime.
func NullTimeHelper(t time.Time) sql.NullTime {
	return sql.NullTime{Time: t, Valid: !t.IsZero()}
}

// OrderRepo handles order and order-item persistence.
type OrderRepo struct {
	db *DB
}

func NewOrderRepo(db *DB) *OrderRepo { return &OrderRepo{db: db} }

func scanOrder(s interface{ Scan(dest ...any) error }) (domain.Order, error) {
	var o domain.Order
	var qrExp, paidAt, expiredAt, fulfilledAt sql.NullTime
	var status, provider, method string
	err := s.Scan(
		&o.ID, &o.Code, &o.CustomerEmail, &o.CustomerName,
		&o.SubtotalCents, &o.DiscountCents, &o.FeeCents, &o.TotalCents,
		&status, &provider, &o.PaymentRef, &method,
		&o.QRPayload, &qrExp, &paidAt, &expiredAt, &fulfilledAt,
		&o.IPAddress, &o.UserAgent, &o.Notes,
		&o.CreatedAt, &o.UpdatedAt,
	)
	if err != nil {
		return o, err
	}
	o.Status = domain.OrderStatus(status)
	o.PaymentProvider = provider
	o.PaymentMethod = method
	if qrExp.Valid {
		t := qrExp.Time
		o.QRExpiresAt = &t
	}
	if paidAt.Valid {
		t := paidAt.Time
		o.PaidAt = &t
	}
	if expiredAt.Valid {
		t := expiredAt.Time
		o.ExpiredAt = &t
	}
	if fulfilledAt.Valid {
		t := fulfilledAt.Time
		o.FulfilledAt = &t
	}
	return o, nil
}

const orderColumns = `id, code, customer_email, customer_name,
	subtotal_cents, discount_cents, fee_cents, total_cents,
	status, payment_provider, payment_ref, payment_method,
	qr_payload, qr_expires_at, paid_at, expired_at, fulfilled_at,
	ip_address, user_agent, notes, created_at, updated_at`

// CreateOrderInput holds the data needed to insert a new order.
type CreateOrderInput struct {
	Code           string
	CustomerEmail  string
	CustomerName   string
	SubtotalCents  int64
	DiscountCents  int64
	FeeCents       int64
	TotalCents     int64
	PaymentProvider string
	PaymentMethod  string
	QRPayload      string
	QRExpiresAt    *sql.NullTime
	IPAddress      string
	UserAgent      string
	Items          []CreateOrderItemInput
}

type CreateOrderItemInput struct {
	ProductID          *int64
	TitleSnapshot      string
	PriceCentsSnapshot int64
	Qty                int
	DownloadToken      string
	MaxDownloads       int
	ExpiresAt          string // RFC3339
}

// Create inserts an order together with all its items in one transaction,
// guaranteeing an order never exists half-written.
func (r *OrderRepo) Create(ctx context.Context, in CreateOrderInput) (domain.Order, error) {
	err := r.db.WithWrite(ctx, func(tx *sql.Tx) error {
		res, err := tx.ExecContext(ctx, `
			INSERT INTO orders (code, customer_email, customer_name,
				subtotal_cents, discount_cents, fee_cents, total_cents,
				status, payment_provider, payment_method,
				qr_payload, qr_expires_at, ip_address, user_agent)
			VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
			in.Code, in.CustomerEmail, in.CustomerName,
			in.SubtotalCents, in.DiscountCents, in.FeeCents, in.TotalCents,
			string(domain.StatusPending), in.PaymentProvider, in.PaymentMethod,
			in.QRPayload, in.QRExpiresAt, in.IPAddress, in.UserAgent,
		)
		if err != nil {
			return fmt.Errorf("insert order: %w", err)
		}
		orderID, err := res.LastInsertId()
		if err != nil {
			return err
		}
		for _, it := range in.Items {
			_, err := tx.ExecContext(ctx, `
				INSERT INTO order_items (order_id, product_id, title_snapshot,
					price_cents_snapshot, qty, download_token, max_downloads, expires_at)
				VALUES (?,?,?,?,?,?,?,?)`,
				orderID, nullableInt64(it.ProductID), it.TitleSnapshot,
				it.PriceCentsSnapshot, it.Qty, it.DownloadToken, it.MaxDownloads, it.ExpiresAt)
			if err != nil {
				return fmt.Errorf("insert order item %q: %w", it.TitleSnapshot, err)
			}
		}
		return nil
	})
	if err != nil {
		return domain.Order{}, err
	}
	return r.GetByCode(ctx, in.Code)
}

func (r *OrderRepo) GetByCode(ctx context.Context, code string) (domain.Order, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+orderColumns+` FROM orders WHERE code = ?`, code)
	o, err := scanOrder(row)
	if err == sql.ErrNoRows {
		return o, domain.ErrOrderNotFound
	}
	return o, err
}

func (r *OrderRepo) GetByID(ctx context.Context, id int64) (domain.Order, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+orderColumns+` FROM orders WHERE id = ?`, id)
	o, err := scanOrder(row)
	if err == sql.ErrNoRows {
		return o, domain.ErrOrderNotFound
	}
	return o, err
}

// GetByPaymentRef finds an order by its provider transaction reference.
func (r *OrderRepo) GetByPaymentRef(ctx context.Context, ref string) (domain.Order, error) {
	row := r.db.QueryRowContext(ctx,
		`SELECT `+orderColumns+` FROM orders WHERE payment_ref = ? ORDER BY id DESC LIMIT 1`, ref)
	o, err := scanOrder(row)
	if err == sql.ErrNoRows {
		return o, domain.ErrOrderNotFound
	}
	return o, err
}

// GetWithItems loads an order plus its items in one round trip.
func (r *OrderRepo) GetWithItems(ctx context.Context, code string) (domain.Order, error) {
	o, err := r.GetByCode(ctx, code)
	if err != nil {
		return o, err
	}
	items, err := r.ListItems(ctx, o.ID)
	if err != nil {
		return o, err
	}
	o.Items = items
	return o, nil
}

// ListItems returns all items belonging to an order.
func (r *OrderRepo) ListItems(ctx context.Context, orderID int64) ([]domain.OrderItem, error) {
	rows, err := r.db.QueryContext(ctx, `
		SELECT oi.id, oi.order_id, oi.product_id, oi.title_snapshot,
		       oi.price_cents_snapshot, oi.qty, oi.download_token,
		       oi.download_count, oi.max_downloads, oi.expires_at, oi.created_at,
		       COALESCE(p.file_name, '')
		FROM order_items oi
		LEFT JOIN products p ON p.id = oi.product_id
		WHERE oi.order_id = ?
		ORDER BY oi.id ASC`, orderID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.OrderItem
	for rows.Next() {
		var it domain.OrderItem
		var productID sql.NullInt64
		if err := rows.Scan(
			&it.ID, &it.OrderID, &productID, &it.TitleSnapshot,
			&it.PriceCentsSnapshot, &it.Qty, &it.DownloadToken,
			&it.DownloadCount, &it.MaxDownloads, &it.ExpiresAt, &it.CreatedAt,
			&it.FileName,
		); err != nil {
			return nil, err
		}
		if productID.Valid {
			pid := productID.Int64
			it.ProductID = &pid
		}
		out = append(out, it)
	}
	return out, rows.Err()
}

// UpdateStatus transitions the order to a new status.
func (r *OrderRepo) UpdateStatus(ctx context.Context, id int64, status domain.OrderStatus) error {
	_, err := r.db.ExecContext(ctx, `
		UPDATE orders
		SET status = ?, updated_at = CURRENT_TIMESTAMP,
		    paid_at      = CASE WHEN ? = 'paid'      THEN CURRENT_TIMESTAMP ELSE paid_at END,
		    fulfilled_at = CASE WHEN ? = 'completed' THEN CURRENT_TIMESTAMP ELSE fulfilled_at END,
		    expired_at   = CASE WHEN ? = 'expired'   THEN CURRENT_TIMESTAMP ELSE expired_at END
		WHERE id = ?`,
		string(status), string(status), string(status), string(status), id)
	if err != nil {
		return fmt.Errorf("update order status: %w", err)
	}
	return nil
}

// UpdatePayment stores the QRIS payload and provider reference on the order.
func (r *OrderRepo) UpdatePayment(ctx context.Context, id int64, paymentRef, qrPayload string, qrExpiresAt *sql.NullTime) error {
	var expVal any
	if qrExpiresAt != nil && qrExpiresAt.Valid {
		expVal = qrExpiresAt.Time.UTC().Format("2006-01-02 15:04:05")
	}
	_, err := r.db.ExecContext(ctx, `
		UPDATE orders
		SET payment_ref = ?, qr_payload = ?, qr_expires_at = ?, updated_at = CURRENT_TIMESTAMP
		WHERE id = ?`, paymentRef, qrPayload, expVal, id)
	return err
}

// UpdateNotes replaces the admin-visible internal notes.
func (r *OrderRepo) UpdateNotes(ctx context.Context, id int64, notes string) error {
	_, err := r.db.ExecContext(ctx,
		`UPDATE orders SET notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?`, notes, id)
	return err
}

// OrderFilter narrows the admin order listing.
type OrderFilter struct {
	Status  string // '' = all
	Page    int
	PerPage int
}

// List returns orders matching the filter, newest first.
func (r *OrderRepo) List(ctx context.Context, f OrderFilter) ([]domain.Order, error) {
	if f.PerPage <= 0 {
		f.PerPage = 20
	}
	if f.Page < 1 {
		f.Page = 1
	}
	offset := (f.Page - 1) * f.PerPage

	q := `SELECT ` + orderColumns + ` FROM orders`
	args := []any{}
	if f.Status != "" {
		q += ` WHERE status = ?`
		args = append(args, f.Status)
	}
	q += ` ORDER BY created_at DESC LIMIT ? OFFSET ?`
	args = append(args, f.PerPage, offset)

	rows, err := r.db.QueryContext(ctx, q, args...)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Order
	for rows.Next() {
		o, err := scanOrder(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, o)
	}
	return out, rows.Err()
}

func (r *OrderRepo) Count(ctx context.Context, f OrderFilter) (int, error) {
	q := `SELECT COUNT(*) FROM orders`
	args := []any{}
	if f.Status != "" {
		q += ` WHERE status = ?`
		args = append(args, f.Status)
	}
	var n int
	err := r.db.QueryRowContext(ctx, q, args...).Scan(&n)
	return n, err
}

// ListPendingForPolling returns pending orders whose QR is still valid, for the
// background payment-polling worker.
func (r *OrderRepo) ListPendingForPolling(ctx context.Context, limit int) ([]domain.Order, error) {
	rows, err := r.db.QueryContext(ctx, `
		SELECT `+orderColumns+` FROM orders
		WHERE status = ? AND qr_expires_at IS NOT NULL AND datetime(qr_expires_at) > datetime('now')
		ORDER BY created_at ASC LIMIT ?`,
		string(domain.StatusPending), limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Order
	for rows.Next() {
		o, err := scanOrder(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, o)
	}
	return out, rows.Err()
}

// ListExpiredPending returns pending orders whose QR window has passed, so the
// expiry worker can mark them expired.
func (r *OrderRepo) ListExpiredPending(ctx context.Context) ([]domain.Order, error) {
	rows, err := r.db.QueryContext(ctx, `
		SELECT `+orderColumns+` FROM orders
		WHERE status = ? AND qr_expires_at IS NOT NULL AND datetime(qr_expires_at) <= datetime('now')
		ORDER BY created_at ASC`, string(domain.StatusPending))
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []domain.Order
	for rows.Next() {
		o, err := scanOrder(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, o)
	}
	return out, rows.Err()
}

// --- order items & downloads -------------------------------------------------

func (r *OrderRepo) GetItemByToken(ctx context.Context, token string) (domain.OrderItem, error) {
	var it domain.OrderItem
	var productID sql.NullInt64
	err := r.db.QueryRowContext(ctx, `
		SELECT oi.id, oi.order_id, oi.product_id, oi.title_snapshot,
		       oi.price_cents_snapshot, oi.qty, oi.download_token,
		       oi.download_count, oi.max_downloads, oi.expires_at, oi.created_at,
		       COALESCE(p.file_name, '')
		FROM order_items oi
		LEFT JOIN products p ON p.id = oi.product_id
		WHERE oi.download_token = ?`, token).Scan(
		&it.ID, &it.OrderID, &productID, &it.TitleSnapshot,
		&it.PriceCentsSnapshot, &it.Qty, &it.DownloadToken,
		&it.DownloadCount, &it.MaxDownloads, &it.ExpiresAt, &it.CreatedAt,
		&it.FileName,
	)
	if productID.Valid {
		pid := productID.Int64
		it.ProductID = &pid
	}
	if err == sql.ErrNoRows {
		return it, domain.ErrOrderNotFound
	}
	return it, err
}

// IncrementDownloadCount bumps the download counter for an item.
func (r *OrderRepo) IncrementDownloadCount(ctx context.Context, itemID int64) error {
	_, err := r.db.ExecContext(ctx,
		`UPDATE order_items SET download_count = download_count + 1 WHERE id = ?`, itemID)
	return err
}

// RecordDownload appends an audit entry for a customer download.
func (r *OrderRepo) RecordDownload(ctx context.Context, itemID int64, ip, ua string) error {
	_, err := r.db.ExecContext(ctx,
		`INSERT INTO downloads (order_item_id, ip_address, user_agent) VALUES (?,?,?)`,
		itemID, ip, ua)
	return err
}
