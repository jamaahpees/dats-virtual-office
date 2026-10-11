// Package mock implements PaymentProvider for local development and tests.
// It accepts everything, so the checkout flow can be exercised end-to-end
// without a live GoPay merchant account. NEVER enabled in production.
package mock

import (
	"context"
	"sync"
	"time"

	"store.hanzserver.online/internal/domain"
)

type Provider struct {
	mu      sync.Mutex
	paid    map[string]bool
	created map[string]time.Time
}

func New() *Provider {
	return &Provider{
		paid:    make(map[string]bool),
		created: make(map[string]time.Time),
	}
}

func (p *Provider) Name() string { return "manual" }

func (p *Provider) CreateQRIS(ctx context.Context, req domain.QRISRequest) (*domain.QRISResponse, error) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.created[req.OrderCode] = time.Now()

	// Return a plausible-looking placeholder QRIS payload. The CRC is not valid
	// against a real template, which is fine: this provider exists to test the
	// surrounding flow, not the QR encoding.
	return &domain.QRISResponse{
		QRPayload:  "00020101021226570011MOCK.PROVIDER.LOCAL0215MOCK000000000010303UMI5204599953033605802ID5907Hanzstore6007Jakarta6304DEAD",
		PaymentRef: "MOCK-" + req.OrderCode,
		ExpiresAt:  time.Now().Add(req.Expiry),
	}, nil
}

func (p *Provider) CheckPayment(ctx context.Context, paymentRef string, expectedAmount int64) (*domain.PaymentStatus, error) {
	p.mu.Lock()
	defer p.mu.Unlock()

	now := time.Now()
	status := &domain.PaymentStatus{
		IsPaid:     false,
		PaymentRef: paymentRef,
		PaidAmount: 0,
		RawStatus:  "pending",
	}

	if paid, ok := p.paid[paymentRef]; ok && paid {
		status.IsPaid = true
		status.PaidAmount = expectedAmount
		status.PaidAt = &now
		status.RawStatus = "settled"
	}
	return status, nil
}

// MarkPaid flips a transaction to settled. Called by the dev-only endpoint
// /api/dev/mock-pay/:code.
func (p *Provider) MarkPaid(paymentRef string) {
	p.mu.Lock()
	defer p.mu.Unlock()
	p.paid[paymentRef] = true
}

func (p *Provider) IsAvailable(ctx context.Context) bool { return true }
