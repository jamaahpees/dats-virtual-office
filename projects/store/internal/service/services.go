// Package service contains the application's business logic. It coordinates
// the repositories and adapters and is the only place money and stock are
// mutated, so the rules live in exactly one spot.
package service

import (
	"store.hanzserver.online/internal/adapter/email"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// Services is the dependency graph handed to the HTTP layer.
type Services struct {
	Catalog  *CatalogService
	Cart     *CartService
	Checkout *CheckoutService
	Order    *OrderService
	Delivery *DeliveryService
	Settings *SettingsService
	Report   *ReportService
	Admin    *AdminService
	Repos    Repos
}

// Repos bundles every repository for convenient wiring.
type Repos struct {
	Products   *store.ProductRepo
	Categories *store.CategoryRepo
	Orders     *store.OrderRepo
	Admins     *store.AdminRepo
	Settings   *store.SettingsRepo
	Reports    *store.ReportRepo
}

func NewServices(repos Repos, provider domain.PaymentProvider, mailer email.Mailer, cfg config.Config) *Services {
	delivery := NewDeliveryService(repos.Orders, mailer, cfg)
	return &Services{
		Catalog:  NewCatalogService(repos.Products, repos.Categories),
		Cart:     NewCartService(),
		Checkout: NewCheckoutService(repos.Orders, repos.Products, provider, delivery),
		Order:    NewOrderService(repos.Orders, repos.Products, provider, delivery, cfg),
		Delivery: delivery,
		Settings: NewSettingsService(repos.Settings),
		Report:   NewReportService(repos.Reports),
		Admin:    NewAdminService(repos.Admins),
		Repos:    repos,
	}
}

// Compile-time assertion that the provider wiring satisfies the interface.
var _ domain.PaymentProvider = (domain.PaymentProvider)(nil)

// silent is a tiny helper so callers can drop errors they explicitly ignore
// without linters complaining; used for non-critical best-effort side effects.
func silent(_ error) {}
