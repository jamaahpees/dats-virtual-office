package handler

import (
	"io/fs"
	"net/http"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/auth"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/service"
	"store.hanzserver.online/internal/transport/http/handler/admin"
	appMiddleware "store.hanzserver.online/internal/transport/http/middleware"
	"store.hanzserver.online/web"
)

func Register(e *echo.Echo, svc *service.Services, cfg config.Config, jwt *auth.JWTService) error {
	// Setup Templates
	subFS, err := fs.Sub(web.TemplatesFS, "templates")
	if err != nil {
		return err
	}

	registry, err := NewTemplateRegistry(subFS)
	if err != nil {
		return err
	}
	e.Renderer = registry

	// Static Assets
	assetsSub, _ := fs.Sub(web.AssetsFS, "assets")
	e.GET("/assets/*", echo.WrapHandler(http.StripPrefix("/assets/", http.FileServer(http.FS(assetsSub)))))

	// Handlers
	storefront := NewStorefrontHandler(svc.Catalog)
	cartHandler := NewCartHandler(svc.Cart, svc.Catalog)
	checkoutHandler := NewCheckoutHandler(svc.Checkout, svc.Order, svc.Cart, svc.Repos.Orders, svc.Repos.Products, cfg)

	adminAuth := admin.NewAuthHandler(svc.Admin, jwt, cfg)
	adminDash := admin.NewDashboardHandler(svc.Report, svc.Catalog)
	adminProd := admin.NewProductHandler(svc.Catalog, cfg)
	adminCat := admin.NewCategoryHandler(svc.Catalog)
	adminOrder := admin.NewOrderAdminHandler(svc.Order, svc.Repos.Orders)
	adminReport := admin.NewReportAdminHandler(svc.Report)
	adminSettings := admin.NewSettingsAdminHandler(svc.Settings)

	// Inject cart cookie middleware globally on all web requests
	e.Use(cartHandler.Middleware())

	// Storefront Public Routes
	e.GET("/", storefront.Home)
	e.GET("/katalog", storefront.Catalog)
	e.GET("/produk/:slug", storefront.ProductDetail)

	// Cart Routes
	e.GET("/cart", cartHandler.ViewCart)
	e.POST("/cart/add", cartHandler.AddToCart)
	e.POST("/cart/update", cartHandler.UpdateCart)
	e.POST("/cart/remove", cartHandler.RemoveFromCart)
	e.POST("/cart/clear", cartHandler.ClearCart)

	// Checkout & Order Routes
	e.GET("/checkout", checkoutHandler.ShowCheckout)
	e.POST("/checkout", checkoutHandler.ProcessCheckout)
	e.GET("/order/:code", checkoutHandler.OrderStatus)
	e.GET("/api/orders/:code/status", checkoutHandler.OrderStatusAPI)
	e.POST("/api/dev/mock-pay/:code", checkoutHandler.MockPay)
	e.GET("/d/:token", checkoutHandler.DownloadItem)

	// Static Info Pages
	e.GET("/tentang", storefront.StaticPage("tentang", "Tentang Kami", "Mengenal platform Hanzstore dan komitmen kami."))
	e.GET("/kontak", storefront.StaticPage("kontak", "Hubungi Kami", "Kanal komunikasi dan bantuan pelanggan."))
	e.GET("/faq", storefront.StaticPage("faq", "Pertanyaan Umum (FAQ)", "Informasi seputar cara order, pembayaran QRIS, dan unduhan."))
	e.GET("/kebijakan", storefront.StaticPage("kebijakan", "Kebijakan Privasi & Ketentuan", "Aturan pengembalian dana dan perlindungan privasi."))

	// Admin Auth Routes (Public)
	e.GET("/admin/login", adminAuth.LoginPage)
	e.POST("/admin/login", adminAuth.Login)
	e.POST("/admin/logout", adminAuth.Logout)

	// Admin Protected Routes (Requires JWT Session)
	adminGroup := e.Group("/admin")
	adminGroup.Use(appMiddleware.AuthRequired(jwt, svc.Admin.Repo()))

	adminGroup.GET("", adminDash.Index)
	adminGroup.GET("/products", adminProd.List)
	adminGroup.GET("/products/new", adminProd.NewForm)
	adminGroup.POST("/products", adminProd.Create)
	adminGroup.GET("/products/:id/edit", adminProd.EditForm)
	adminGroup.POST("/products/:id", adminProd.Update)
	adminGroup.POST("/products/:id/delete", adminProd.Delete)

	adminGroup.GET("/categories", adminCat.List)
	adminGroup.POST("/categories", adminCat.Create)

	adminGroup.GET("/orders", adminOrder.List)
	adminGroup.GET("/orders/:code", adminOrder.Detail)
	adminGroup.POST("/orders/:id/confirm", adminOrder.ManualConfirm)
	adminGroup.POST("/orders/:code/resend-email", adminOrder.ResendEmail)

	adminGroup.GET("/reports", adminReport.Index)
	adminGroup.GET("/reports/export", adminReport.ExportCSV)

	adminGroup.GET("/settings", adminSettings.Index)
	adminGroup.POST("/settings", adminSettings.Update)

	return nil
}
