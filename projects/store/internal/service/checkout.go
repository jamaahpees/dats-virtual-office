package service

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"strings"
	"time"

	"github.com/google/uuid"

	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// CheckoutService owns the purchase workflow: cart -> order -> dynamic QRIS -> status polling.
type CheckoutService struct {
	orders   *store.OrderRepo
	products *store.ProductRepo
	provider domain.PaymentProvider
	delivery *DeliveryService
}

func NewCheckoutService(orders *store.OrderRepo, products *store.ProductRepo,
	provider domain.PaymentProvider, delivery *DeliveryService) *CheckoutService {
	return &CheckoutService{orders: orders, products: products, provider: provider, delivery: delivery}
}

// CheckoutInput is the validated payload from the storefront checkout form.
type CheckoutInput struct {
	Email     string
	Name      string
	Cart      Cart
	IPAddress string
	UserAgent string
}

// CheckoutResult is everything the frontend needs for the order-status page.
type CheckoutResult struct {
	Order     domain.Order
	QRPayload string
}

// Checkout runs the happy-path checkout and returns the order + QRIS.
func (s *CheckoutService) Checkout(ctx context.Context, in CheckoutInput) (CheckoutResult, error) {
	if len(in.Cart.Lines) == 0 {
		return CheckoutResult{}, errors.New("keranjang kosong")
	}

	// Validate stock and calculate subtotal.
	var subtotal int64
	var items []store.CreateOrderItemInput
	for _, line := range in.Cart.Lines {
		p, err := s.products.GetByID(ctx, line.ProductID)
		if err != nil {
			return CheckoutResult{}, fmt.Errorf("produk tidak ditemukan: %s", line.Title)
		}
		if !p.HasStock() {
			return CheckoutResult{}, fmt.Errorf("%s habis", p.Title)
		}
		subtotal += p.PriceCents * int64(line.Qty)

		expiry := time.Now().Add(time.Duration(p.DownloadExpiryHours) * time.Hour)
		items = append(items, store.CreateOrderItemInput{
			ProductID:          &p.ID,
			TitleSnapshot:      p.Title,
			PriceCentsSnapshot: p.PriceCents,
			Qty:                line.Qty,
			DownloadToken:      uuid.NewString(),
			MaxDownloads:       p.MaxDownloads * line.Qty,
			ExpiresAt:          expiry.Format(time.RFC3339),
		})
	}

	// Create the order (pending).
	code := NewOrderCode()
	order, err := s.orders.Create(ctx, store.CreateOrderInput{
		Code:            code,
		CustomerEmail:   strings.ToLower(in.Email),
		CustomerName:    in.Name,
		SubtotalCents:   subtotal,
		TotalCents:      subtotal,
		PaymentProvider: s.provider.Name(),
		PaymentMethod:   "qris",
		IPAddress:       in.IPAddress,
		UserAgent:       in.UserAgent,
		Items:           items,
	})
	if err != nil {
		return CheckoutResult{}, fmt.Errorf("membuat order: %w", err)
	}

	// Generate dynamic QRIS.
	qr, err := s.provider.CreateQRIS(ctx, domain.QRISRequest{
		OrderCode:   order.Code,
		AmountCents: order.TotalCents,
		CustomerName: in.Name,
		Expiry:      15 * time.Minute,
	})
	if err != nil {
		slog.Warn("create qris failed, order tetap dibuat", "order", order.Code, "err", err)
	} else {
		_ = s.orders.UpdatePayment(ctx, order.ID, qr.PaymentRef, qr.QRPayload, nil)
		order.QRPayload = qr.QRPayload
		order.PaymentRef = qr.PaymentRef
		order.QRExpiresAt = &qr.ExpiresAt
	}

	return CheckoutResult{Order: order, QRPayload: qr.QRPayload}, nil
}

// Status returns the compact payload the frontend polls while waiting for payment.
type Status struct {
	Code       string `json:"code"`
	Status     string `json:"status"`
	TotalCents int64  `json:"total_cents"`
	Total      string `json:"total"`
	QRPayload  string `json:"qr_payload,omitempty"`
	ExpiresAt  *time.Time `json:"expires_at,omitempty"`
	PaidAt     *time.Time `json:"paid_at,omitempty"`
	Items      []StatusItem `json:"items"`
}

type StatusItem struct {
	Title       string `json:"title"`
	Qty         int    `json:"qty"`
	PriceCents  int64  `json:"price_cents"`
	DownloadURL string `json:"download_url,omitempty"`
	Token       string `json:"token,omitempty"`
}

// StatusFor renders the polling payload for an order.
func (s *CheckoutService) StatusFor(ctx context.Context, code string) (Status, error) {
	o, err := s.orders.GetWithItems(ctx, code)
	if err != nil {
		return Status{}, err
	}
	st := Status{
		Code:       o.Code,
		Status:     string(o.Status),
		TotalCents: o.TotalCents,
		Total:      o.FormattedTotal(),
		QRPayload:  o.QRPayload,
		ExpiresAt:  o.QRExpiresAt,
		PaidAt:     o.PaidAt,
	}
	for _, it := range o.Items {
		si := StatusItem{Title: it.TitleSnapshot, Qty: it.Qty, PriceCents: it.PriceCentsSnapshot}
		if o.IsPaid() {
			si.Token = it.DownloadToken
			si.DownloadURL = "/d/" + it.DownloadToken
		}
		st.Items = append(st.Items, si)
	}
	return st, nil
}

// PollPending asks the provider about still-open orders. This is the webhook
// fallback: if GoPay's callback never arrives, the customer still gets their
// purchase within a few seconds.
func (s *CheckoutService) PollPending(ctx context.Context) {
	pending, err := s.orders.ListPendingForPolling(ctx, 50)
	if err != nil {
		slog.Warn("poll pending list failed", "err", err)
		return
	}
	for _, o := range pending {
		status, err := s.provider.CheckPayment(ctx, o.PaymentRef, o.TotalCents)
		if err != nil {
			continue
		}
		if status.IsPaid {
			if err := s.orders.UpdateStatus(ctx, o.ID, domain.StatusPaid); err != nil {
				slog.Warn("confirm from poll failed", "order", o.Code, "err", err)
			}
		}
	}
}

// ConfirmPayment is the webhook / admin override: mark an order paid.
func (s *CheckoutService) ConfirmPayment(ctx context.Context, orderID int64) error {
	o, err := s.orders.GetByID(ctx, orderID)
	if err != nil {
		return err
	}
	if o.IsPaid() {
		return nil
	}
	return s.orders.UpdateStatus(ctx, orderID, domain.StatusPaid)
}
