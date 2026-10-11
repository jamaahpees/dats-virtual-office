package gopay

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"strings"
	"time"

	"store.hanzserver.online/internal/domain"
)

// Client implements PaymentProvider for a GoPay MERCHANT account using dynamic
// QRIS. All calls are authenticated with the merchant's server API key, which
// never leaves the server.
type Client struct {
	baseURL     string
	apiKey      string
	merchantID  string
	httpClient  *http.Client
	qrisStatic  string
}

func NewClient(baseURL, apiKey, merchantID, qrisStatic string) *Client {
	return &Client{
		baseURL:    strings.TrimRight(baseURL, "/"),
		apiKey:     apiKey,
		merchantID: merchantID,
		qrisStatic: qrisStatic,
		httpClient: &http.Client{Timeout: 30 * time.Second},
	}
}

func (c *Client) Name() string { return "gopay" }

// CreateQRIS generates a dynamic QRIS carrying the exact order amount. When the
// merchant API is unreachable we still produce a locally-computed dynamic QRIS
// from the static template (fallback path), so the customer can always pay.
func (c *Client) CreateQRIS(ctx context.Context, req domain.QRISRequest) (*domain.QRISResponse, error) {
	ref := req.OrderCode

	// Preferred path: ask the provider for a tracked dynamic QRIS.
	if c.apiKey != "" && c.merchantID != "" {
		if resp, err := c.createRemote(ctx, req); err == nil {
			return resp, nil
		}
	}

	// Fallback: derive the dynamic QRIS locally from the static template.
	if c.qrisStatic == "" {
		return nil, domain.ErrInvalidQRPayload
	}
	payload, err := GenerateDynamicQRIS(c.qrisStatic, req.AmountCents)
	if err != nil {
		return nil, err
	}
	return &domain.QRISResponse{
		QRPayload:  payload,
		PaymentRef: "LOCAL-" + ref,
		ExpiresAt:  time.Now().Add(req.Expiry),
	}, nil
}

func (c *Client) createRemote(ctx context.Context, req domain.QRISRequest) (*domain.QRISResponse, error) {
	body, _ := json.Marshal(map[string]any{
		"amount":      req.AmountCents,
		"merchant_id": c.merchantID,
		"order_code":  req.OrderCode,
		"expiry_min":  int(req.Expiry / time.Minute),
	})

	httpReq, err := http.NewRequestWithContext(ctx, "POST",
		c.baseURL+"/merchant/qris/create", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	httpReq.Header.Set("Authorization", "Bearer "+c.apiKey)
	httpReq.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, domain.ErrPaymentProviderDown
	}

	var r struct {
		Success bool `json:"success"`
		Data    struct {
			Payload       string    `json:"payload"`
			TransactionID string    `json:"transaction_id"`
			ExpiresAt     time.Time `json:"expires_at"`
		} `json:"data"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&r); err != nil {
		return nil, err
	}
	if !r.Success || r.Data.Payload == "" {
		return nil, domain.ErrPaymentFailed
	}
	return &domain.QRISResponse{
		QRPayload:  r.Data.Payload,
		PaymentRef: r.Data.TransactionID,
		ExpiresAt:  r.Data.ExpiresAt,
	}, nil
}

// CheckPayment asks the provider whether the transaction settled.
func (c *Client) CheckPayment(ctx context.Context, paymentRef string, expectedAmount int64) (*domain.PaymentStatus, error) {
	if c.apiKey == "" {
		return nil, domain.ErrPaymentFailed
	}

	body, _ := json.Marshal(map[string]any{
		"transaction_id": paymentRef,
		"expected_amount": expectedAmount,
	})
	httpReq, err := http.NewRequestWithContext(ctx, "POST",
		c.baseURL+"/merchant/transactions/check", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	httpReq.Header.Set("Authorization", "Bearer "+c.apiKey)
	httpReq.Header.Set("Content-Type", "application/json")

	resp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, domain.ErrPaymentProviderDown
	}

	var r struct {
		Success bool `json:"success"`
		Data    struct {
			Status        string    `json:"status"`
			PaidAmount    int64     `json:"paid_amount"`
			PaidAt        time.Time `json:"paid_at"`
			TransactionID string    `json:"transaction_id"`
		} `json:"data"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&r); err != nil {
		return nil, err
	}
	if !r.Success {
		return nil, domain.ErrPaymentFailed
	}

	now := time.Now()
	status := &domain.PaymentStatus{
		IsPaid:     r.Data.Status == "settled" || r.Data.Status == "completed" || r.Data.Status == "capture",
		PaymentRef: r.Data.TransactionID,
		PaidAmount: r.Data.PaidAmount,
		RawStatus:  r.Data.Status,
	}
	if status.IsPaid && !r.Data.PaidAt.IsZero() {
		status.PaidAt = &r.Data.PaidAt
	} else if status.IsPaid {
		status.PaidAt = &now
	}
	return status, nil
}

func (c *Client) IsAvailable(ctx context.Context) bool {
	return c.apiKey != "" && c.merchantID != "" || c.qrisStatic != ""
}
