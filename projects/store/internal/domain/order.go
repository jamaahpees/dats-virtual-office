package domain

import (
	"errors"
	"time"
)

var (
	ErrOrderNotFound = errors.New("order not found")
	ErrOrderExpired  = errors.New("order is expired")
	ErrOrderPaid     = errors.New("order already paid")
	ErrDownloadExpired = errors.New("download link has expired")
	ErrDownloadLimit   = errors.New("download limit reached")
	ErrInvalidOrderCode = errors.New("invalid order code")
)

type OrderStatus string

const (
	StatusPending   OrderStatus = "pending"
	StatusPaid      OrderStatus = "paid"
	StatusExpired   OrderStatus = "expired"
	StatusFailed    OrderStatus = "failed"
	StatusRefunded  OrderStatus = "refunded"
	StatusCompleted OrderStatus = "completed"
)

// Order represents a customer purchase transaction.
type Order struct {
	ID              int64       `json:"id"`
	Code            string      `json:"code"`
	CustomerEmail   string      `json:"customer_email"`
	CustomerName    string      `json:"customer_name"`
	SubtotalCents   int64       `json:"subtotal_cents"`
	DiscountCents   int64       `json:"discount_cents"`
	FeeCents        int64       `json:"fee_cents"`
	TotalCents      int64       `json:"total_cents"`
	Status          OrderStatus `json:"status"`
	PaymentProvider string      `json:"payment_provider"` // 'gopay', 'manual'
	PaymentRef      string      `json:"payment_ref"`      // GoPay invoice/transaction id
	PaymentMethod   string      `json:"payment_method"`   // 'qris', 'bank_transfer'
	QRPayload       string      `json:"qr_payload"`       // EMVCo raw string for dynamic QRIS
	QRExpiresAt     *time.Time  `json:"qr_expires_at"`
	PaidAt          *time.Time  `json:"paid_at"`
	ExpiredAt       *time.Time  `json:"expired_at"`
	FulfilledAt     *time.Time  `json:"fulfilled_at"`
	IPAddress       string      `json:"-"`
	UserAgent       string      `json:"-"`
	Notes           string      `json:"notes"`
	CreatedAt       time.Time   `json:"created_at"`
	UpdatedAt       time.Time   `json:"updated_at"`

	Items []OrderItem `json:"items,omitempty"`
}

func (o Order) FormattedTotal() string {
	return FormatRupiah(o.TotalCents)
}

func (o Order) FormattedSubtotal() string {
	return FormatRupiah(o.SubtotalCents)
}

// IsPending reports whether the order is waiting for customer payment.
func (o Order) IsPending() bool {
	return o.Status == StatusPending
}

// IsPaid reports whether payment has been received and confirmed.
func (o Order) IsPaid() bool {
	return o.Status == StatusPaid || o.Status == StatusCompleted
}

// OrderItem is a purchased product snapshot within an order.
type OrderItem struct {
	ID                 int64     `json:"id"`
	OrderID            int64     `json:"order_id"`
	ProductID          *int64    `json:"product_id"`
	TitleSnapshot      string    `json:"title"`
	PriceCentsSnapshot int64     `json:"price_cents"`
	Qty                int       `json:"qty"`
	DownloadToken      string    `json:"download_token"` // signed download token
	DownloadCount      int       `json:"download_count"`
	MaxDownloads       int       `json:"max_downloads"`
	ExpiresAt          time.Time `json:"expires_at"`
	CreatedAt          time.Time `json:"created_at"`

	// Joined fields (when loaded)
	FileName string `json:"file_name,omitempty"`
}

func (oi OrderItem) FormattedPrice() string {
	return FormatRupiah(oi.PriceCentsSnapshot)
}

// CanDownload checks whether customer is still eligible to download this item.
func (oi OrderItem) CanDownload() error {
	if time.Now().After(oi.ExpiresAt) {
		return ErrDownloadExpired
	}
	if oi.MaxDownloads > 0 && oi.DownloadCount >= oi.MaxDownloads {
		return ErrDownloadLimit
	}
	return nil
}

// DownloadLog is an audit trail entry for a customer download.
type DownloadLog struct {
	ID           int64     `json:"id"`
	OrderItemID  int64     `json:"order_item_id"`
	IPAddress    string    `json:"ip_address"`
	UserAgent    string    `json:"user_agent"`
	DownloadedAt time.Time `json:"downloaded_at"`
}
