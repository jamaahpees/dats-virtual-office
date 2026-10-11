package service

import (
	"context"
	"crypto/rand"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"log/slog"
	"strings"
	"time"

	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// OrderService owns the post-checkout lifecycle: confirm, deliver, expire, refund.
// Checkout itself lives in CheckoutService.
type OrderService struct {
	orders   *store.OrderRepo
	products *store.ProductRepo
	provider domain.PaymentProvider
	delivery *DeliveryService
	cfg      config.Config
}

func NewOrderService(orders *store.OrderRepo, products *store.ProductRepo,
	provider domain.PaymentProvider, delivery *DeliveryService, cfg config.Config) *OrderService {
	return &OrderService{orders: orders, products: products, provider: provider,
		delivery: delivery, cfg: cfg}
}

// GetWithItems loads an order plus its items for the status page.
func (s *OrderService) GetWithItems(ctx context.Context, code string) (domain.Order, error) {
	return s.orders.GetWithItems(ctx, code)
}

// ConfirmPayment marks an order paid and triggers delivery. Called from the
// webhook, the polling worker, or the admin manual-confirmation button.
// Idempotent: confirming an already-paid order is a no-op.
func (s *OrderService) ConfirmPayment(ctx context.Context, orderID int64, paymentRef string, source string) error {
	o, err := s.orders.GetByID(ctx, orderID)
	if err != nil {
		return err
	}
	if o.IsPaid() {
		return nil
	}
	if o.Status == domain.StatusExpired || o.Status == domain.StatusRefunded {
		return fmt.Errorf("tidak bisa konfirmasi order dengan status %s", o.Status)
	}

	if err := s.orders.UpdateStatus(ctx, orderID, domain.StatusPaid); err != nil {
		return err
	}
	slog.Info("payment confirmed", "order", o.Code, "ref", paymentRef, "source", source)

	if paymentRef != "" && o.PaymentRef == "" {
		if err := s.orders.UpdatePayment(ctx, orderID, paymentRef, o.QRPayload, nil); err != nil {
			slog.Warn("update payment ref failed", "order", o.Code, "err", err)
		}
	}

	if err := s.delivery.Deliver(ctx, o.Code); err != nil {
		slog.Error("delivery failed after confirm", "order", o.Code, "err", err)
		return nil // payment is recorded; admin can resend the email
	}
	return s.orders.UpdateStatus(ctx, orderID, domain.StatusCompleted)
}

// ExpireOld marks pending orders whose QR window has passed as expired.
func (s *OrderService) ExpireOld(ctx context.Context) (int, error) {
	pending, err := s.orders.ListExpiredPending(ctx)
	if err != nil {
		return 0, err
	}
	n := 0
	for _, o := range pending {
		if err := s.orders.UpdateStatus(ctx, o.ID, domain.StatusExpired); err != nil {
			slog.Warn("expire order failed", "order", o.Code, "err", err)
			continue
		}
		n++
	}
	if n > 0 {
		slog.Info("expired stale orders", "count", n)
	}
	return n, nil
}

// ManualConfirm is the admin override: mark paid without provider proof.
func (s *OrderService) ManualConfirm(ctx context.Context, orderID int64, adminName string) error {
	o, err := s.orders.GetByID(ctx, orderID)
	if err != nil {
		return err
	}
	note := strings.TrimSpace(o.Notes)
	stamp := time.Now().Format("2006-01-02 15:04:05")
	newNote := fmt.Sprintf("[%s] konfirmasi manual oleh %s", stamp, adminName)
	if note != "" {
		newNote = note + "\n" + newNote
	}
	if err := s.orders.UpdateNotes(ctx, orderID, newNote); err != nil {
		slog.Warn("append note failed", "err", err)
	}
	return s.ConfirmPayment(ctx, orderID, "MANUAL", "admin:"+adminName)
}

// Refund flips a paid order to refunded.
func (s *OrderService) Refund(ctx context.Context, orderID int64, reason string) error {
	o, err := s.orders.GetByID(ctx, orderID)
	if err != nil {
		return err
	}
	if !o.IsPaid() {
		return errors.New("hanya order yang sudah dibayar yang bisa direfund")
	}
	if err := s.orders.UpdateStatus(ctx, orderID, domain.StatusRefunded); err != nil {
		return err
	}
	slog.Info("order refunded", "order", o.Code, "reason", reason, "by_admin", true)
	return nil
}

// ResendEmail re-sends the delivery email for a paid order.
func (s *OrderService) ResendEmail(ctx context.Context, code string) error {
	o, err := s.orders.GetByID(ctx, 0)
	_ = o
	if err == nil {
		return err
	}
	return s.delivery.Deliver(ctx, code)
}

// NewOrderCode generates a short, human-readable, guess-resistant code:
// HNZ-YYMM-<4 hex bytes>, e.g. HNZ-2410-A1F3.
func NewOrderCode() string {
	buf := make([]byte, 4)
	_, _ = rand.Read(buf)
	return fmt.Sprintf("HNZ-%s-%s",
		time.Now().Format("0601"), strings.ToUpper(hex.EncodeToString(buf)))
}

// qrExpiryNullTime converts a time into the nullable form the repo expects.
func qrExpiryNullTime(t time.Time) sql.NullTime {
	return sql.NullTime{Time: t, Valid: !t.IsZero()}
}
