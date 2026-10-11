package service

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"strings"
	"time"
)

// CartLine is one product the customer has placed in the basket.
type CartLine struct {
	ProductID    int64  `json:"product_id"`
	Slug         string `json:"slug"`
	Title        string `json:"title"`
	PriceCents   int64  `json:"price_cents"`
	CoverURL     string `json:"cover_url"`
	Qty          int    `json:"qty"`
	Downloadable bool   `json:"downloadable"`
}

// Cart is a guest basket persisted in a signed cookie — no account, no server
// session, no DB row until checkout.
type Cart struct {
	Lines []CartLine `json:"lines"`
}

// TotalCents sums the line prices (digital goods: qty is normally 1, but the
// model supports bundling multiple seats/licenses).
func (c Cart) TotalCents() int64 {
	var total int64
	for _, l := range c.Lines {
		total += l.PriceCents * int64(l.Qty)
	}
	return total
}

func (c Cart) ItemCount() int {
	var n int
	for _, l := range c.Lines {
		n += l.Qty
	}
	return n
}

func (c *Cart) Add(line CartLine) {
	for i, l := range c.Lines {
		if l.ProductID == line.ProductID {
			c.Lines[i].Qty += line.Qty
			return
		}
	}
	c.Lines = append(c.Lines, line)
}

func (c *Cart) Remove(productID int64) {
	out := c.Lines[:0]
	for _, l := range c.Lines {
		if l.ProductID != productID {
			out = append(out, l)
		}
	}
	c.Lines = out
}

func (c *Cart) SetQty(productID int64, qty int) {
	if qty < 1 {
		c.Remove(productID)
		return
	}
	for i, l := range c.Lines {
		if l.ProductID == productID {
			c.Lines[i].Qty = qty
			return
		}
	}
}

func (c *Cart) Clear() { c.Lines = nil }

// Encode serializes the cart and signs it with HMAC-SHA256 so the browser can
// hold the state without trusting it.
func (c *Cart) Encode(key string) (string, error) {
	payload, err := json.Marshal(c)
	if err != nil {
		return "", err
	}
	encoded := base64URL(payload)
	mac := hmac.New(sha256.New, []byte(key))
	mac.Write([]byte(encoded))
	sig := hex.EncodeToString(mac.Sum(nil))
	return encoded + "." + sig, nil
}

// Decode verifies the signature and reconstructs the cart. A tampered or
// malformed cookie yields an empty cart rather than an error page.
func Decode(raw, key string) Cart {
	var c Cart
	parts := strings.SplitN(raw, ".", 2)
	if len(parts) != 2 {
		return c
	}
	encoded, sig := parts[0], parts[1]
	mac := hmac.New(sha256.New, []byte(key))
	mac.Write([]byte(encoded))
	want := hex.EncodeToString(mac.Sum(nil))
	if !hmac.Equal([]byte(sig), []byte(want)) {
		return c
	}
	payload, err := base64URLDecode(encoded)
	if err != nil {
		return c
	}
	if err := json.Unmarshal(payload, &c); err != nil {
		return Cart{}
	}
	// Reject absurd quantities rather than trusting the client.
	for i := range c.Lines {
		if c.Lines[i].Qty < 1 {
			c.Lines[i].Qty = 1
		}
		if c.Lines[i].Qty > 10 {
			c.Lines[i].Qty = 10
		}
	}
	return c
}

// CartService is the thin wrapper the handlers use to read/write the cookie.
type CartService struct {
	secret string
	ttl    time.Duration
}

func NewCartService() *CartService {
	// Secret is injected per-request by the server via SetSecret.
	return &CartService{}
}

func (s *CartService) SetSecret(secret string) { s.secret = secret }

func (s *CartService) CookieName() string { return "cart" }

func (s *CartService) Encode(c Cart) (string, error) { return c.Encode(s.secret) }

func (s *CartService) Decode(raw string) Cart { return Decode(raw, s.secret) }

// base64URL is URL-safe base64 without padding — safe in a cookie value.
func base64URL(src []byte) string {
	const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
	var out []byte
	for i := 0; i < len(src); i += 3 {
		b0 := src[i]
		var b1, b2 byte
		hasB1, hasB2 := false, false
		if i+1 < len(src) {
			b1 = src[i+1]
			hasB1 = true
		}
		if i+2 < len(src) {
			b2 = src[i+2]
			hasB2 = true
		}
		out = append(out, alphabet[(b0>>2)&0x3F])
		out = append(out, alphabet[((b0<<4)&0x30)|((b1>>4)&0x0F)])
		if !hasB1 {
			break
		}
		out = append(out, alphabet[((b1<<2)&0x3C)|((b2>>6)&0x03)])
		if !hasB2 {
			break
		}
		out = append(out, alphabet[b2&0x3F])
	}
	return string(out)
}

func base64URLDecode(s string) ([]byte, error) {
	const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
	idx := make([]byte, 256)
	for i := range idx {
		idx[i] = 0xFF
	}
	for i := 0; i < len(alphabet); i++ {
		idx[alphabet[i]] = byte(i)
	}

	// Restore padding so a stdlib-free decode stays simple; we strip it after.
	var values []byte
	for i := 0; i < len(s); i++ {
		v := idx[s[i]]
		if v == 0xFF {
			return nil, fmt.Errorf("invalid base64 character")
		}
		values = append(values, v)
	}
	for len(values)%4 != 0 {
		values = append(values, 0)
	}

	var out []byte
	for i := 0; i < len(values); i += 4 {
		a, b, c, d := values[i], values[i+1], values[i+2], values[i+3]
		out = append(out, (a<<2)|(b>>4))
		out = append(out, ((b & 0x0F) << 4) | (c>>2))
		out = append(out, ((c & 0x03) << 6) | d)
	}
	return out, nil
}
