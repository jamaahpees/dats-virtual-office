package service_test

import (
	"context"
	"path/filepath"
	"testing"
	"time"

	"store.hanzserver.online/internal/adapter/email"
	"store.hanzserver.online/internal/adapter/payment/mock"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/service"
	"store.hanzserver.online/internal/store"
)

func setupTestServices(t *testing.T) (*service.Services, *store.DB) {
	t.Helper()
	dir := t.TempDir()
	dbPath := filepath.Join(dir, "test_services.db")

	db, err := store.Open(context.Background(), dbPath)
	if err != nil {
		t.Fatalf("failed to open test db: %v", err)
	}
	t.Cleanup(func() { db.Close() })

	cfg := config.Config{
		App: config.AppConfig{
			Name:      "Hanzstore Test",
			PublicURL: "http://localhost:7575",
		},
		Files: config.FileConfig{
			UploadDir: dir,
		},
	}

	repos := service.Repos{
		Products:   store.NewProductRepo(db),
		Categories: store.NewCategoryRepo(db),
		Orders:     store.NewOrderRepo(db),
		Admins:     store.NewAdminRepo(db),
		Settings:   store.NewSettingsRepo(db),
		Reports:    store.NewReportRepo(db),
	}

	provider := mock.New()
	mailer := email.NewLogMailer()
	svc := service.NewServices(repos, provider, mailer, cfg)
	return svc, db
}

func TestCart_Operations(t *testing.T) {
	cart := service.Cart{}
	if cart.ItemCount() != 0 || cart.TotalCents() != 0 {
		t.Fatal("empty cart should have 0 items and 0 total")
	}

	cart.Add(service.CartLine{
		ProductID:  1,
		Slug:       "ebook-1",
		Title:      "Ebook Golang",
		PriceCents: 50000,
		Qty:        1,
	})
	if cart.ItemCount() != 1 || cart.TotalCents() != 50000 {
		t.Fatalf("cart expected 1 item 50000 cents, got %d items %d cents", cart.ItemCount(), cart.TotalCents())
	}

	// Add same item increases qty
	cart.Add(service.CartLine{
		ProductID:  1,
		Slug:       "ebook-1",
		Title:      "Ebook Golang",
		PriceCents: 50000,
		Qty:        2,
	})
	if cart.ItemCount() != 3 || cart.TotalCents() != 150000 {
		t.Fatalf("cart expected 3 items 150000 cents, got %d items %d cents", cart.ItemCount(), cart.TotalCents())
	}

	// HMAC sign encode & decode
	key := "super-secure-secret-key-for-test-32b"
	encoded, err := cart.Encode(key)
	if err != nil {
		t.Fatalf("failed to encode cart: %v", err)
	}

	decoded := service.Decode(encoded, key)
	if decoded.ItemCount() != 3 || decoded.TotalCents() != 150000 {
		t.Fatalf("decoded cart mismatch: got %d items, %d cents", decoded.ItemCount(), decoded.TotalCents())
	}

	// Tampered cart fails to decode to original
	tampered := encoded + "hack"
	tamperedDecoded := service.Decode(tampered, key)
	if len(tamperedDecoded.Lines) != 0 {
		t.Fatal("tampered cart must decode to empty cart")
	}
}

func TestCheckout_HappyPath(t *testing.T) {
	svc, _ := setupTestServices(t)
	ctx := context.Background()

	cat, err := svc.Repos.Categories.Create(ctx, domain.Category{
		Slug: "programming",
		Name: "Programming",
	})
	if err != nil {
		t.Fatalf("create category: %v", err)
	}

	prod, err := svc.Repos.Products.Create(ctx, domain.Product{
		Slug:                "microservices-go",
		Title:               "Microservices dengan Go",
		PriceCents:          75000,
		CategoryID:          &cat.ID,
		IsActive:            true,
		Stock:               -1,
		MaxDownloads:        3,
		DownloadExpiryHours: 48,
	})
	if err != nil {
		t.Fatalf("create product: %v", err)
	}

	cart := service.Cart{}
	cart.Add(service.CartLine{
		ProductID:  prod.ID,
		Slug:       prod.Slug,
		Title:      prod.Title,
		PriceCents: prod.PriceCents,
		Qty:        1,
	})

	in := service.CheckoutInput{
		Name:      "Adnan Tester",
		Email:     "adnan@adnanpay.com",
		Cart:      cart,
		IPAddress: "127.0.0.1",
		UserAgent: "Unit-Test",
	}

	res, err := svc.Checkout.Checkout(ctx, in)
	if err != nil {
		t.Fatalf("checkout failed: %v", err)
	}

	if res.Order.Code == "" {
		t.Fatal("order code should not be empty")
	}
	if res.Order.TotalCents != 75000 {
		t.Errorf("order total = %d, want 75000", res.Order.TotalCents)
	}
	if res.Order.Status != domain.StatusPending {
		t.Errorf("initial status = %s, want pending", res.Order.Status)
	}

	// Check status API payload
	st, err := svc.Checkout.StatusFor(ctx, res.Order.Code)
	if err != nil {
		t.Fatalf("status for order failed: %v", err)
	}
	if st.Status != "pending" {
		t.Errorf("status = %s, want pending", st.Status)
	}

	// Confirm payment
	err = svc.Order.ConfirmPayment(ctx, res.Order.ID, "TRX-MOCK-12345", "test")
	if err != nil {
		t.Fatalf("confirm payment failed: %v", err)
	}

	paidOrder, err := svc.Order.GetWithItems(ctx, res.Order.Code)
	if err != nil {
		t.Fatalf("get order after payment: %v", err)
	}
	if paidOrder.Status != domain.StatusCompleted {
		t.Errorf("order status after confirm = %s, want completed", paidOrder.Status)
	}
	if len(paidOrder.Items) != 1 {
		t.Fatalf("order items len = %d, want 1", len(paidOrder.Items))
	}
	if paidOrder.Items[0].DownloadToken == "" {
		t.Fatal("item download token should not be empty")
	}

	// Verify token validity
	tokenItem, err := svc.Repos.Orders.GetItemByToken(ctx, paidOrder.Items[0].DownloadToken)
	if err != nil {
		t.Fatalf("get item by token failed: %v", err)
	}
	if err := tokenItem.CanDownload(); err != nil {
		t.Fatalf("can download check failed: %v", err)
	}
}

func TestOrder_Expiry(t *testing.T) {
	svc, _ := setupTestServices(t)
	ctx := context.Background()

	// Create an expired pending order
	past := time.Now().Add(-1 * time.Hour).Format(time.RFC3339)
	in := store.CreateOrderInput{
		Code:            "HNZ-TEST-EXPIRED",
		CustomerEmail:   "expired@adnanpay.com",
		CustomerName:    "Expired Test",
		SubtotalCents:   25000,
		TotalCents:      25000,
		PaymentProvider: "gopay",
		PaymentMethod:   "qris",
		Items: []store.CreateOrderItemInput{
			{
				TitleSnapshot:      "Expired Book",
				PriceCentsSnapshot: 25000,
				Qty:                1,
				DownloadToken:      "tok-expired-123",
				ExpiresAt:          past,
			},
		},
	}

	ord, err := svc.Repos.Orders.Create(ctx, in)
	if err != nil {
		t.Fatalf("failed to create order: %v", err)
	}

	// Mark QR as expired (use UTC so SQLite datetime('now') comparison works correctly)
	nullPast := store.NullTimeHelper(time.Now().UTC().Add(-30 * time.Minute))
	_ = svc.Repos.Orders.UpdatePayment(ctx, ord.ID, "REF-EXP", "QR-EXP", &nullPast)

	n, err := svc.Order.ExpireOld(ctx)
	if err != nil {
		t.Fatalf("expire old failed: %v", err)
	}
	if n != 1 {
		t.Errorf("expired orders count = %d, want 1", n)
	}

	updated, err := svc.Repos.Orders.GetByID(ctx, ord.ID)
	if err != nil {
		t.Fatalf("get order failed: %v", err)
	}
	if updated.Status != domain.StatusExpired {
		t.Errorf("order status = %s, want expired", updated.Status)
	}
}
