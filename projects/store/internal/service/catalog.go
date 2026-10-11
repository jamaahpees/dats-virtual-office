package service

import (
	"context"
	"errors"
	"fmt"
	"strings"

	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// CatalogService handles storefront browsing: listings, search, and detail.
type CatalogService struct {
	products   *store.ProductRepo
	categories *store.CategoryRepo
}

func NewCatalogService(products *store.ProductRepo, categories *store.CategoryRepo) *CatalogService {
	return &CatalogService{products: products, categories: categories}
}

func (s *CatalogService) Categories(ctx context.Context) ([]domain.Category, error) {
	return s.categories.List(ctx)
}

type HomeView struct {
	Featured   []domain.Product
	Categories []domain.Category
}

func (s *CatalogService) Home(ctx context.Context) (HomeView, error) {
	var hv HomeView
	featured, err := s.products.ListFeatured(ctx, 6)
	if err != nil {
		return hv, err
	}
	cats, err := s.categories.List(ctx)
	if err != nil {
		return hv, err
	}
	hv.Featured = featured
	hv.Categories = cats
	return hv, nil
}

// CatalogPage is one page of search/filter results plus pagination metadata.
type CatalogPage struct {
	Products   []domain.Product
	Categories []domain.Category
	Page       int
	PerPage    int
	Total      int
	Pages      int
	Query      string
	CategorySlug string
	Sort       string
}

func (p CatalogPage) HasPrev() bool { return p.Page > 1 }
func (p CatalogPage) HasNext() bool { return p.Page < p.Pages }

// List returns the filtered catalog page for the storefront.
func (s *CatalogService) List(ctx context.Context, query, categorySlug, sort string, page int) (CatalogPage, error) {
	var page_out CatalogPage
	perPage := 12

	cats, err := s.categories.List(ctx)
	if err != nil {
		return page_out, err
	}

	var catID *int64
	if categorySlug != "" {
		cat, err := s.categories.GetBySlug(ctx, categorySlug)
		if err != nil {
			if errors.Is(err, domain.ErrProductNotFound) {
				return page_out, fmt.Errorf("kategori tidak ditemukan")
			}
			return page_out, err
		}
		catID = &cat.ID
	}

	if page < 1 {
		page = 1
	}
	f := store.ProductFilter{Query: strings.TrimSpace(query), CategoryID: catID, Sort: sort, Page: page, PerPage: perPage}

	products, err := s.products.List(ctx, f)
	if err != nil {
		return page_out, err
	}
	total, err := s.products.Count(ctx, f)
	if err != nil {
		return page_out, err
	}

	pages := total / perPage
	if total%perPage > 0 {
		pages++
	}
	return CatalogPage{
		Products:     products,
		Categories:   cats,
		Page:         page,
		PerPage:      perPage,
		Total:        total,
		Pages:        pages,
		Query:        query,
		CategorySlug: categorySlug,
		Sort:         sort,
	}, nil
}

func (s *CatalogService) GetBySlug(ctx context.Context, slug string) (domain.Product, error) {
	p, err := s.products.GetBySlug(ctx, slug)
	if err != nil {
		return p, err
	}
	if !p.IsActive {
		return p, domain.ErrProductInactive
	}
	return p, nil
}

// GetForAdmin returns a product regardless of active state, for the admin panel.
func (s *CatalogService) GetForAdmin(ctx context.Context, id int64) (domain.Product, error) {
	return s.products.GetByID(ctx, id)
}

// AdminList lists every product including drafts/inactive ones.
func (s *CatalogService) AdminList(ctx context.Context, page int) ([]domain.Product, error) {
	return s.products.ListAll(ctx, page, 20)
}

// ProductInput is the validated payload for create/update.
type ProductInput struct {
	Title               string `validate:"required,min=3,max=200"`
	Description         string
	CoverURL            string
	PriceCents          int64  `validate:"min=0"`
	OriginalPriceCents  int64  `validate:"min=0"`
	CategorySlug        string
	IsFeatured          bool
	IsActive            bool
	Stock               int    `validate:"min=-1"`
	MaxDownloads        int    `validate:"min=1"`
	DownloadExpiryHours int    `validate:"min=1"`
	FilePath            string
	FileSizeBytes       int64
	FileName            string
}

func (s *CatalogService) Create(ctx context.Context, in ProductInput) (domain.Product, error) {
	p := domain.Product{
		Slug:                slugify(in.Title),
		Title:               in.Title,
		Description:         in.Description,
		CoverURL:            in.CoverURL,
		PriceCents:          in.PriceCents,
		OriginalPriceCents:  in.OriginalPriceCents,
		FilePath:            in.FilePath,
		FileSizeBytes:       in.FileSizeBytes,
		FileName:            in.FileName,
		IsFeatured:          in.IsFeatured,
		IsActive:            in.IsActive,
		Stock:               in.Stock,
		MaxDownloads:        in.MaxDownloads,
		DownloadExpiryHours: in.DownloadExpiryHours,
	}
	if in.CategorySlug != "" {
		cat, err := s.categories.GetBySlug(ctx, in.CategorySlug)
		if err == nil {
			p.CategoryID = &cat.ID
		}
	}
	// Guarantee a unique slug on insert.
	p.Slug = s.uniqueSlug(ctx, p.Slug, 0)
	return s.products.Create(ctx, p)
}

func (s *CatalogService) Update(ctx context.Context, id int64, in ProductInput) (domain.Product, error) {
	p, err := s.products.GetByID(ctx, id)
	if err != nil {
		return p, err
	}
	p.Title = in.Title
	p.Description = in.Description
	p.CoverURL = in.CoverURL
	p.PriceCents = in.PriceCents
	p.OriginalPriceCents = in.OriginalPriceCents
	p.IsFeatured = in.IsFeatured
	p.IsActive = in.IsActive
	p.Stock = in.Stock
	p.MaxDownloads = in.MaxDownloads
	p.DownloadExpiryHours = in.DownloadExpiryHours
	if in.FilePath != "" {
		p.FilePath = in.FilePath
		p.FileSizeBytes = in.FileSizeBytes
		p.FileName = in.FileName
	}
	p.CategoryID = nil
	if in.CategorySlug != "" {
		if cat, err := s.categories.GetBySlug(ctx, in.CategorySlug); err == nil {
			p.CategoryID = &cat.ID
		}
	}
	return s.products.Update(ctx, p)
}

func (s *CatalogService) Delete(ctx context.Context, id int64) error {
	return s.products.Delete(ctx, id)
}

// CreateCategory adds a new catalog category.
func (s *CatalogService) CreateCategory(ctx context.Context, name, description string) (domain.Category, error) {
	return s.categories.Create(ctx, domain.Category{
		Slug:        slugify(name),
		Name:        name,
		Description: description,
	})
}

// slugify builds a URL-safe slug from a title (Indonesian + ASCII).
func slugify(s string) string {
	s = strings.ToLower(strings.TrimSpace(s))
	repl := map[rune]rune{
		' ': '-', '_': '-', '/': '-', '\\': '-',
		'á': 'a', 'à': 'a', 'ä': 'a', 'â': 'a',
		'é': 'e', 'è': 'e', 'ë': 'e', 'ê': 'e',
		'í': 'i', 'ì': 'i', 'ï': 'i', 'î': 'i',
		'ó': 'o', 'ò': 'o', 'ö': 'o', 'ô': 'o',
		'ú': 'u', 'ù': 'u', 'ü': 'u', 'û': 'u',
		'ñ': 'n', 'ç': 'c',
	}
	var b strings.Builder
	for _, r := range s {
		if v, ok := repl[r]; ok {
			b.WriteRune(v)
			continue
		}
		if (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') || r == '-' {
			b.WriteRune(r)
		}
	}
	out := b.String()
	for strings.Contains(out, "--") {
		out = strings.ReplaceAll(out, "--", "-")
	}
	out = strings.Trim(out, "-")
	if out == "" {
		return "produk"
	}
	if len(out) > 80 {
		out = out[:80]
	}
	return out
}

// uniqueSlug appends -2, -3, ... until the slug is free for the given owner.
func (s *CatalogService) uniqueSlug(ctx context.Context, base string, excludeID int64) string {
	slug := base
	for i := 2; i < 100; i++ {
		p, err := s.products.GetBySlug(ctx, slug)
		if err != nil || p.ID == excludeID {
			return slug
		}
		// Try to preserve the numeric suffix style of the original.
		if i == 2 {
			slug = base + "-2"
		} else {
			slug = base + "-" + itoa(i)
		}
	}
	return base + "-" + itoa(9999)
}

func itoa(n int) string {
	if n == 0 {
		return "0"
	}
	var b []byte
	neg := n < 0
	if neg {
		n = -n
	}
	for n > 0 {
		b = append([]byte{byte('0' + n%10)}, b...)
		n /= 10
	}
	if neg {
		b = append([]byte{'-'}, b...)
	}
	return string(b)
}
