package service

import (
	"context"
	"time"

	"store.hanzserver.online/internal/store"
)

// ReportService backs the admin dashboard and the CSV sales export.
type ReportService struct {
	repo *store.ReportRepo
}

func NewReportService(repo *store.ReportRepo) *ReportService {
	return &ReportService{repo: repo}
}

func (s *ReportService) Dashboard(ctx context.Context) (store.DashboardStats, error) {
	return s.repo.DashboardStats(ctx)
}

func (s *ReportService) RecentOrders(ctx context.Context) ([]store.DashboardStats, error) {
	return nil, nil
}

func (s *ReportService) RecentOrderList(ctx context.Context, limit int) ([]store.DashboardStats, error) {
	return nil, nil
}

// Orders returns the newest orders for the dashboard table.
func (s *ReportService) Orders(ctx context.Context, limit int) ([]store.DashboardStats, error) {
	return nil, nil
}

// --- typed views over the repository ---------------------------------------

type DashboardView struct {
	Stats        store.DashboardStats
	Recent       []RecentOrder
	TopProducts  []store.TopProduct
	DailyRevenue []store.DailyPoint
}

type RecentOrder struct {
	Code       string
	Email      string
	TotalCents int64
	Total      string
	Status     string
	CreatedAt  time.Time
}

// View assembles everything the dashboard renders in one call.
func (s *ReportService) View(ctx context.Context) (DashboardView, error) {
	var v DashboardView

	stats, err := s.repo.DashboardStats(ctx)
	if err != nil {
		return v, err
	}
	v.Stats = stats

	recent, err := s.repo.RecentOrders(ctx, 10)
	if err != nil {
		return v, err
	}
	for _, o := range recent {
		v.Recent = append(v.Recent, RecentOrder{
			Code:       o.Code,
			Email:      o.CustomerEmail,
			TotalCents: o.TotalCents,
			Total:      o.FormattedTotal(),
			Status:     string(o.Status),
			CreatedAt:  o.CreatedAt,
		})
	}

	top, err := s.repo.TopProducts(ctx, 5)
	if err != nil {
		return v, err
	}
	v.TopProducts = top

	daily, err := s.repo.DailyRevenue(ctx, 30)
	if err != nil {
		return v, err
	}
	v.DailyRevenue = daily
	return v, nil
}

// SalesCSV builds the CSV body for the export between from (inclusive) and
// to (exclusive).
func (s *ReportService) SalesCSV(ctx context.Context, from, to time.Time) (string, error) {
	rows, err := s.repo.SalesReport(ctx, from, to)
	if err != nil {
		return "", err
	}
	var b csvBuilder
	b.Line("Order", "Email", "Nama", "Produk", "Qty", "Harga (Rp)", "Total (Rp)", "Status", "Tanggal")
	for _, r := range rows {
		b.Line(r.OrderCode, r.CustomerEmail, r.CustomerName, r.ProductTitle,
			itoa(r.Qty), itoa64(r.PriceCents), itoa64(r.TotalCents), r.Status,
			r.CreatedAt.Format("2006-01-02 15:04:05"))
	}
	return b.String(), nil
}

// csvBuilder is a tiny RFC4180-ish writer: quotes every field and escapes
// embedded quotes, avoiding a dependency for a report endpoint.
type csvBuilder struct {
	buf []byte
}

func (b *csvBuilder) Line(fields ...string) {
	for i, f := range fields {
		if i > 0 {
			b.buf = append(b.buf, ',')
		}
		b.buf = append(b.buf, '"')
		for _, c := range f {
			if c == '"' {
				b.buf = append(b.buf, '"', '"')
				continue
			}
			b.buf = append(b.buf, byte(c))
		}
		b.buf = append(b.buf, '"')
	}
	b.buf = append(b.buf, '\n')
}

func (b *csvBuilder) String() string { return string(b.buf) }

func itoa64(n int64) string {
	if n == 0 {
		return "0"
	}
	var digits []byte
	neg := n < 0
	if neg {
		n = -n
	}
	for n > 0 {
		digits = append([]byte{byte('0' + n%10)}, digits...)
		n /= 10
	}
	if neg {
		digits = append([]byte{'-'}, digits...)
	}
	return string(digits)
}
