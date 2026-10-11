package domain

import (
	"context"
	"errors"
	"time"
)

var (
	ErrPaymentFailed      = errors.New("payment processing failed")
	ErrInvalidQRPayload   = errors.New("invalid QRIS payload")
	ErrPaymentProviderDown = errors.New("payment provider unreachable")
	ErrSessionExpired     = errors.New("payment session expired, re-login required")
)

// QRISRequest is the input needed to generate a dynamic QRIS for an order.
type QRISRequest struct {
	OrderCode   string
	AmountCents int64
	CustomerName string
	Expiry      time.Duration
}

// QRISResponse is the output of dynamic QRIS creation.
type QRISResponse struct {
	QRPayload   string    // raw EMVCo string to render as QR code
	PaymentRef  string    // provider transaction / invoice ID
	ExpiresAt   time.Time
}

// PaymentStatus represents the outcome of checking a transaction.
type PaymentStatus struct {
	IsPaid     bool
	PaymentRef string
	PaidAmount int64
	PaidAt     *time.Time
	RawStatus  string
}

// PaymentProvider is the adapter interface every payment gateway must implement.
// This decouples the core order service from GoPay, Midtrans, or Xendit.
type PaymentProvider interface {
	// Name returns the provider slug ('gopay', 'midtrans', 'manual').
	Name() string

	// CreateQRIS generates a dynamic QRIS with custom nominal and expiry.
	CreateQRIS(ctx context.Context, req QRISRequest) (*QRISResponse, error)

	// CheckPayment inspects transaction status by reference or amount.
	CheckPayment(ctx context.Context, paymentRef string, expectedAmount int64) (*PaymentStatus, error)

	// IsAvailable reports whether the provider is configured and healthy.
	IsAvailable(ctx context.Context) bool
}
