package store

import (
	"context"
	"time"

	"store.hanzserver.online/internal/domain"
)

// ReportRepo provides aggregate queries for the admin dashboard and CSV exports.
type ReportRepo struct {
	db *DB
}

func NewReportRepo(db *DB) *ReportRepo { return &ReportRepo{db: db} }

// DashboardStats summarizes revenue and order volume for the dashboard.
type DashboardStats struct {
	TodayRevenueCents   int64 `json:"today_revenue_cents"`
	TodayOrders         int   `json:"today_orders"`
	MonthRevenueCents   int64 `json:"month_revenue_cents"`
	MonthOrders         int   `json:"month_orders"`
	PendingOrders       int   `json:"pending_orders"`
	ActiveProducts      int   `json:"active_products"`
	TodayRevenue        string `json:"today_revenue"`
	MonthRevenue        string `json:"month_revenue"`
}

func (r *ReportRepo) DashboardStats(ctx context.Context) (DashboardStats, error) {
	var s DashboardStats
	now := time.Now()
	todayStart := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, now.Location())
	monthStart := time.Date(now.Year(), now.Month(), 1, 0, 0, 0, 0, now.Location())

	paidSQL := `SELECT COALESCE(SUM(total_cents),0), COUNT(*) FROM orders
	            WHERE status IN ('paid','completed') AND created_at >= ?`

	var tRev, mRev int64
	var tOrd, mOrd int
	if err := r.db.QueryRowContext(ctx, paidSQL, todayStart).Scan(&tRev, &tOrd); err != nil {
		return s, err
	}
	if err := r.db.QueryRowContext(ctx, paidSQL, monthStart).Scan(&mRev, &mOrd); err != nil {
		return s, err
	}
	var pending int
	if err := r.db.QueryRowContext(ctx,
		`SELECT COUNT(*) FROM orders WHERE status = 'pending'`).Scan(&pending); err != nil {
		return s, err
	}
	var active int
	if err := r.db.QueryRowContext(ctx,
		`SELECT COUNT(*) FROM products WHERE is_active = 1`).Scan(&active); err != nil {
		return s, err
	}

	s = DashboardStats{
		TodayRevenueCents: tRev,
		TodayOrders:       tOrd,
		MonthRevenueCents: mRev,
		MonthOrders:       mOrd,
		PendingOrders:     pending,
		ActiveProducts:    active,
	}
	s.TodayRevenue = domain.FormatRupiah(tRev)
	s.MonthRevenue = domain.FormatRupiah(mRev)
	return s, nil
}

// RecentOrders returns the newest orders for the dashboard table.
func (r *ReportRepo) RecentOrders(ctx context.Context, limit int) ([]domain.Order, error) {
	if limit <= 0 {
		limit = 10
	}
	rows, err := r.db.QueryContext(ctx,
		`SELECT `+orderColumns+` FROM orders ORDER BY created_at DESC LIMIT ?`, limit)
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

// TopProduct is a bestseller row for the dashboard.
type TopProduct struct {
	Title    string `json:"title"`
	QtySold  int64  `json:"qty_sold"`
	Revenue  int64  `json:"revenue"`
	RevenueFormatted string `json:"revenue_formatted"`
}

func (r *ReportRepo) TopProducts(ctx context.Context, limit int) ([]TopProduct, error) {
	if limit <= 0 {
		limit = 5
	}
	rows, err := r.db.QueryContext(ctx, `
		SELECT oi.title_snapshot,
		       COALESCE(SUM(oi.qty),0),
		       COALESCE(SUM(oi.price_cents_snapshot * oi.qty),0)
		FROM order_items oi
		JOIN orders o ON o.id = oi.order_id
		WHERE o.status IN ('paid','completed')
		GROUP BY oi.product_id, oi.title_snapshot
		ORDER BY revenue DESC LIMIT ?`, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []TopProduct
	for rows.Next() {
		var t TopProduct
		if err := rows.Scan(&t.Title, &t.QtySold, &t.Revenue); err != nil {
			return nil, err
		}
		t.RevenueFormatted = domain.FormatRupiah(t.Revenue)
		out = append(out, t)
	}
	return out, rows.Err()
}

// DailyPoint is one day of the revenue chart.
type DailyPoint struct {
	Day     string `json:"day"`
	Orders  int    `json:"orders"`
	Revenue int64  `json:"revenue"`
}

// DailyRevenue returns per-day totals for the last `days` days.
func (r *ReportRepo) DailyRevenue(ctx context.Context, days int) ([]DailyPoint, error) {
	if days <= 0 {
		days = 30
	}
	since := time.Now().AddDate(0, 0, -days)
	rows, err := r.db.QueryContext(ctx, `
		SELECT DATE(created_at) AS day, COUNT(*) AS orders, COALESCE(SUM(total_cents),0)
		FROM orders
		WHERE status IN ('paid','completed') AND created_at >= ?
		GROUP BY DATE(created_at)
		ORDER BY day ASC`, since)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []DailyPoint
	for rows.Next() {
		var p DailyPoint
		if err := rows.Scan(&p.Day, &p.Orders, &p.Revenue); err != nil {
			return nil, err
		}
		out = append(out, p)
	}
	return out, rows.Err()
}

// CustomerRow is one customer in the customer list.
type CustomerRow struct {
	Email       string `json:"email"`
	Name        string `json:"name"`
	OrderCount  int    `json:"order_count"`
	TotalSpent  int64  `json:"total_spent"`
	LastOrderAt string `json:"last_order_at"`
}

func (r *ReportRepo) Customers(ctx context.Context, page, perPage int) ([]CustomerRow, error) {
	if perPage <= 0 {
		perPage = 20
	}
	if page < 1 {
		page = 1
	}
	offset := (page - 1) * perPage
	rows, err := r.db.QueryContext(ctx, `
		SELECT customer_email,
		       MAX(customer_name),
		       COUNT(*),
		       COALESCE(SUM(total_cents),0),
		       MAX(created_at)
		FROM orders
		WHERE status IN ('paid','completed')
		GROUP BY customer_email
		ORDER BY MAX(created_at) DESC
		LIMIT ? OFFSET ?`, perPage, offset)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []CustomerRow
	for rows.Next() {
		var c CustomerRow
		if err := rows.Scan(&c.Email, &c.Name, &c.OrderCount, &c.TotalSpent, &c.LastOrderAt); err != nil {
			return nil, err
		}
		out = append(out, c)
	}
	return out, rows.Err()
}

func (r *ReportRepo) CustomerCount(ctx context.Context) (int, error) {
	var n int
	err := r.db.QueryRowContext(ctx,
		`SELECT COUNT(DISTINCT customer_email) FROM orders WHERE status IN ('paid','completed')`).Scan(&n)
	return n, err
}

// SalesRow is one line of the CSV sales report.
type SalesRow struct {
	OrderCode    string
	CustomerEmail string
	CustomerName  string
	ProductTitle  string
	Qty          int
	PriceCents   int64
	TotalCents   int64
	Status       string
	CreatedAt    time.Time
}

// SalesReport returns order-item rows for CSV export between from/to.
func (r *ReportRepo) SalesReport(ctx context.Context, from, to time.Time) ([]SalesRow, error) {
	rows, err := r.db.QueryContext(ctx, `
		SELECT o.code, o.customer_email, o.customer_name,
		       oi.title_snapshot, oi.qty, oi.price_cents_snapshot,
		       oi.price_cents_snapshot * oi.qty,
		       o.status, o.created_at
		FROM order_items oi
		JOIN orders o ON o.id = oi.order_id
		WHERE o.created_at >= ? AND o.created_at < ?
		ORDER BY o.created_at ASC`, from, to)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	var out []SalesRow
	for rows.Next() {
		var s SalesRow
		if err := rows.Scan(&s.OrderCode, &s.CustomerEmail, &s.CustomerName,
			&s.ProductTitle, &s.Qty, &s.PriceCents, &s.TotalCents,
			&s.Status, &s.CreatedAt); err != nil {
			return nil, err
		}
		out = append(out, s)
	}
	return out, rows.Err()
}
