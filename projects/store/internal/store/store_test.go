package store_test

import (
	"context"
	"path/filepath"
	"testing"

	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

func setupTestDB(t *testing.T) *store.DB {
	t.Helper()
	dir := t.TempDir()
	dbPath := filepath.Join(dir, "test.db")

	db, err := store.Open(context.Background(), dbPath)
	if err != nil {
		t.Fatalf("failed to open test db: %v", err)
	}
	t.Cleanup(func() { db.Close() })
	return db
}

func TestProductRepo_CRUD(t *testing.T) {
	db := setupTestDB(t)
	ctx := context.Background()

	catRepo := store.NewCategoryRepo(db)
	cat, err := catRepo.Create(ctx, domain.Category{
		Slug: "ebook",
		Name: "Ebook",
	})
	if err != nil {
		t.Fatalf("create category error: %v", err)
	}

	prodRepo := store.NewProductRepo(db)
	p := domain.Product{
		Slug:                "test-ebook",
		Title:               "Test Ebook Golang",
		Description:         "Belajar Go dari dasar",
		CoverURL:            "https://example.com/cover.jpg",
		PriceCents:          50000,
		OriginalPriceCents:  100000,
		CategoryID:          &cat.ID,
		IsFeatured:          true,
		IsActive:            true,
		Stock:               -1,
		MaxDownloads:        5,
		DownloadExpiryHours: 72,
	}

	created, err := prodRepo.Create(ctx, p)
	if err != nil {
		t.Fatalf("create product error: %v", err)
	}
	if created.ID == 0 {
		t.Fatal("expected product ID > 0")
	}

	fetched, err := prodRepo.GetBySlug(ctx, "test-ebook")
	if err != nil {
		t.Fatalf("get by slug error: %v", err)
	}
	if fetched.Title != p.Title {
		t.Errorf("title = %q, want %q", fetched.Title, p.Title)
	}

	// List featured
	featured, err := prodRepo.ListFeatured(ctx, 10)
	if err != nil {
		t.Fatalf("list featured error: %v", err)
	}
	if len(featured) != 1 {
		t.Errorf("len(featured) = %d, want 1", len(featured))
	}
}

func TestOrderRepo_CreateAndRetrieve(t *testing.T) {
	db := setupTestDB(t)
	ctx := context.Background()

	orderRepo := store.NewOrderRepo(db)
	in := store.CreateOrderInput{
		Code:            "ORD-TEST-12345",
		CustomerEmail:   "buyer@example.com",
		CustomerName:    "Buyer Test",
		SubtotalCents:   50000,
		DiscountCents:   0,
		FeeCents:        0,
		TotalCents:      50000,
		PaymentProvider: "gopay",
		PaymentMethod:   "qris",
		IPAddress:       "127.0.0.1",
		UserAgent:       "Go-Test",
		Items: []store.CreateOrderItemInput{
			{
				TitleSnapshot:      "Item Satu",
				PriceCentsSnapshot: 50000,
				Qty:                1,
				DownloadToken:      "tok-xyz-999",
				MaxDownloads:       5,
				ExpiresAt:          "2026-12-31T23:59:59Z",
			},
		},
	}

	order, err := orderRepo.Create(ctx, in)
	if err != nil {
		t.Fatalf("failed to create order: %v", err)
	}
	if order.Code != "ORD-TEST-12345" {
		t.Errorf("code = %q, want ORD-TEST-12345", order.Code)
	}

	withItems, err := orderRepo.GetWithItems(ctx, "ORD-TEST-12345")
	if err != nil {
		t.Fatalf("failed to get order with items: %v", err)
	}
	if len(withItems.Items) != 1 {
		t.Fatalf("items count = %d, want 1", len(withItems.Items))
	}
	if withItems.Items[0].TitleSnapshot != "Item Satu" {
		t.Errorf("item title = %q, want Item Satu", withItems.Items[0].TitleSnapshot)
	}

	// Update status
	if err := orderRepo.UpdateStatus(ctx, order.ID, domain.StatusPaid); err != nil {
		t.Fatalf("failed to update status: %v", err)
	}
	updated, _ := orderRepo.GetByID(ctx, order.ID)
	if updated.Status != domain.StatusPaid {
		t.Errorf("status = %q, want %q", updated.Status, domain.StatusPaid)
	}
}
