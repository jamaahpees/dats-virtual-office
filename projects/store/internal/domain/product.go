// Package domain contains pure business entities, value objects, and errors.
// It has NO dependencies on HTTP, database, or external libraries.
package domain

import (
	"errors"
	"fmt"
	"strings"
	"time"
)

var (
	ErrProductNotFound = errors.New("product not found")
	ErrProductInactive = errors.New("product is inactive")
	ErrProductOutOfStock = errors.New("product out of stock")
	ErrInvalidSlug     = errors.New("invalid product slug")
	ErrInvalidPrice    = errors.New("price must be greater than or equal to 0")
)

// Product represents a digital good in the store (ebook, template, preset, etc).
type Product struct {
	ID                  int64     `json:"id"`
	Slug                string    `json:"slug"`
	Title               string    `json:"title"`
	Description         string    `json:"description"`
	CoverURL            string    `json:"cover_url"`
	PriceCents          int64     `json:"price_cents"`          // in Rupiah (no decimal)
	OriginalPriceCents  int64     `json:"original_price_cents"` // strikethrough price, 0 if no discount
	FilePath            string    `json:"-"`                    // relative to UPLOAD_DIR (never exposed via JSON)
	FileSizeBytes       int64     `json:"file_size_bytes"`
	FileName            string    `json:"file_name"`            // original filename for Download header
	CategoryID          *int64    `json:"category_id"`
	CategoryName        string    `json:"category_name,omitempty"`
	IsFeatured          bool      `json:"is_featured"`
	IsActive            bool      `json:"is_active"`
	Stock               int       `json:"stock"`                // -1 = unlimited
	MaxDownloads        int       `json:"max_downloads"`
	DownloadExpiryHours int       `json:"download_expiry_hours"`
	CreatedAt           time.Time `json:"created_at"`
	UpdatedAt           time.Time `json:"updated_at"`
}

// FormattedPrice returns "Rp 150.000" style string for presentation.
func (p Product) FormattedPrice() string {
	return FormatRupiah(p.PriceCents)
}

// FormattedOriginalPrice returns strikethrough formatted price or empty if no discount.
func (p Product) FormattedOriginalPrice() string {
	if p.OriginalPriceCents <= p.PriceCents {
		return ""
	}
	return FormatRupiah(p.OriginalPriceCents)
}

// DiscountPercent returns discount percentage if original price is higher.
func (p Product) DiscountPercent() int {
	if p.OriginalPriceCents <= p.PriceCents || p.OriginalPriceCents == 0 {
		return 0
	}
	disc := float64(p.OriginalPriceCents-p.PriceCents) / float64(p.OriginalPriceCents) * 100
	return int(disc)
}

// HumanFileSize returns e.g. "12.4 MB" or "840 KB".
func (p Product) HumanFileSize() string {
	if p.FileSizeBytes <= 0 {
		return "-"
	}
	const (
		kb = 1024
		mb = kb * 1024
		gb = mb * 1024
	)
	switch {
	case p.FileSizeBytes >= gb:
		return fmt.Sprintf("%.2f GB", float64(p.FileSizeBytes)/float64(gb))
	case p.FileSizeBytes >= mb:
		return fmt.Sprintf("%.1f MB", float64(p.FileSizeBytes)/float64(mb))
	case p.FileSizeBytes >= kb:
		return fmt.Sprintf("%.0f KB", float64(p.FileSizeBytes)/float64(kb))
	default:
		return fmt.Sprintf("%d B", p.FileSizeBytes)
	}
}

// HasStock reports whether the product can be purchased right now.
func (p Product) HasStock() bool {
	return p.IsActive && (p.Stock == -1 || p.Stock > 0)
}

// Category groups products for browsing.
type Category struct {
	ID          int64     `json:"id"`
	Slug        string    `json:"slug"`
	Name        string    `json:"name"`
	Description string    `json:"description"`
	SortOrder   int       `json:"sort_order"`
	CreatedAt   time.Time `json:"created_at"`
}

// FormatRupiah formats integer cents into Indonesian currency: "Rp 150.000".
func FormatRupiah(amount int64) string {
	if amount == 0 {
		return "Rp 0"
	}
	sign := ""
	if amount < 0 {
		sign = "-"
		amount = -amount
	}
	str := fmt.Sprintf("%d", amount)
	n := len(str)
	if n <= 3 {
		return fmt.Sprintf("%sRp %s", sign, str)
	}

	var parts []string
	remainder := n % 3
	if remainder > 0 {
		parts = append(parts, str[:remainder])
	}
	for i := remainder; i < n; i += 3 {
		parts = append(parts, str[i:i+3])
	}
	return fmt.Sprintf("%sRp %s", sign, strings.Join(parts, "."))
}
