package handler

import (
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/service"
	"store.hanzserver.online/internal/store"
)

type CheckoutHandler struct {
	checkoutSvc *service.CheckoutService
	orderSvc    *service.OrderService
	cartSvc     *service.CartService
	ordersRepo  *store.OrderRepo
	prodsRepo   *store.ProductRepo
	cfg         config.Config
}

func NewCheckoutHandler(
	checkoutSvc *service.CheckoutService,
	orderSvc *service.OrderService,
	cartSvc *service.CartService,
	ordersRepo *store.OrderRepo,
	prodsRepo *store.ProductRepo,
	cfg config.Config,
) *CheckoutHandler {
	return &CheckoutHandler{
		checkoutSvc: checkoutSvc,
		orderSvc:    orderSvc,
		cartSvc:     cartSvc,
		ordersRepo:  ordersRepo,
		prodsRepo:   prodsRepo,
		cfg:         cfg,
	}
}

func (h *CheckoutHandler) getCart(c echo.Context) service.Cart {
	cookie, err := c.Cookie(h.cartSvc.CookieName())
	if err != nil || cookie.Value == "" {
		return service.Cart{}
	}
	return h.cartSvc.Decode(cookie.Value)
}

func (h *CheckoutHandler) clearCart(c echo.Context) {
	c.SetCookie(&http.Cookie{
		Name:     h.cartSvc.CookieName(),
		Value:    "",
		Path:     "/",
		MaxAge:   -1,
		HttpOnly: true,
		SameSite: http.SameSiteLaxMode,
	})
}

// ShowCheckout renders the checkout form.
func (h *CheckoutHandler) ShowCheckout(c echo.Context) error {
	cart := h.getCart(c)
	if len(cart.Lines) == 0 {
		return c.Redirect(http.StatusSeeOther, "/cart")
	}

	return c.Render(http.StatusOK, "pages/checkout", map[string]interface{}{
		"Cart":  cart,
		"Name":  "",
		"Email": "",
		"Error": "",
	})
}

// ProcessCheckout validates input, creates order, generates dynamic QRIS, clears cart.
func (h *CheckoutHandler) ProcessCheckout(c echo.Context) error {
	cart := h.getCart(c)
	if len(cart.Lines) == 0 {
		return c.Redirect(http.StatusSeeOther, "/cart")
	}

	name := strings.TrimSpace(c.FormValue("customer_name"))
	email := strings.TrimSpace(c.FormValue("customer_email"))
	if name == "" || email == "" || !strings.Contains(email, "@") {
		return c.Render(http.StatusBadRequest, "pages/checkout", map[string]interface{}{
			"Cart":  cart,
			"Name":  name,
			"Email": email,
			"Error": "Nama lengkap dan email aktif wajib diisi.",
		})
	}

	in := service.CheckoutInput{
		Name:      name,
		Email:     email,
		Cart:      cart,
		IPAddress: c.RealIP(),
		UserAgent: c.Request().UserAgent(),
	}

	res, err := h.checkoutSvc.Checkout(c.Request().Context(), in)
	if err != nil {
		return c.Render(http.StatusBadRequest, "pages/checkout", map[string]interface{}{
			"Cart":  cart,
			"Name":  name,
			"Email": email,
			"Error": "Gagal memproses pesanan: " + err.Error(),
		})
	}

	h.clearCart(c)
	return c.Redirect(http.StatusSeeOther, "/order/"+res.Order.Code)
}

// OrderStatus renders payment status, dynamic QRIS, and download links.
func (h *CheckoutHandler) OrderStatus(c echo.Context) error {
	code := c.Param("code")
	if code == "" {
		return c.Redirect(http.StatusSeeOther, "/katalog")
	}

	order, err := h.orderSvc.GetWithItems(c.Request().Context(), code)
	if err != nil {
		if errors.Is(err, domain.ErrOrderNotFound) {
			return c.String(http.StatusNotFound, "Pesanan tidak ditemukan.")
		}
		return c.String(http.StatusInternalServerError, "Gagal mengambil data pesanan.")
	}

	return c.Render(http.StatusOK, "pages/order_status", map[string]interface{}{
		"Order":       order,
		"MockEnabled": h.cfg.GoPay.Mock || !h.cfg.App.IsProduction(),
	})
}

// OrderStatusAPI returns JSON status for frontend polling.
func (h *CheckoutHandler) OrderStatusAPI(c echo.Context) error {
	code := c.Param("code")
	st, err := h.checkoutSvc.StatusFor(c.Request().Context(), code)
	if err != nil {
		return c.JSON(http.StatusNotFound, map[string]string{"error": "order not found"})
	}
	return c.JSON(http.StatusOK, st)
}

// MockPay simulates successful payment in dev/test mode.
func (h *CheckoutHandler) MockPay(c echo.Context) error {
	if h.cfg.App.IsProduction() && !h.cfg.GoPay.Mock {
		return c.JSON(http.StatusForbidden, map[string]string{"error": "mock disabled in production"})
	}

	code := c.Param("code")
	order, err := h.orderSvc.GetWithItems(c.Request().Context(), code)
	if err != nil {
		return c.JSON(http.StatusNotFound, map[string]string{"error": "order not found"})
	}

	if err := h.orderSvc.ConfirmPayment(c.Request().Context(), order.ID, "MOCK-"+code, "dev-mock"); err != nil {
		return c.JSON(http.StatusInternalServerError, map[string]string{"error": err.Error()})
	}

	return c.Redirect(http.StatusSeeOther, "/order/"+code)
}

// DownloadItem securely serves the digital product file if token is valid.
func (h *CheckoutHandler) DownloadItem(c echo.Context) error {
	token := c.Param("token")
	if token == "" {
		return c.String(http.StatusBadRequest, "Token unduhan tidak valid.")
	}

	ctx := c.Request().Context()
	item, err := h.ordersRepo.GetItemByToken(ctx, token)
	if err != nil {
		return c.String(http.StatusNotFound, "Link unduhan tidak valid atau sudah kadaluwarsa.")
	}

	if err := item.CanDownload(); err != nil {
		return c.String(http.StatusGone, "Batas unduhan telah tercapai atau masa aktif habis.")
	}

	if item.ProductID == nil {
		return c.String(http.StatusNotFound, "Produk terkait tidak ditemukan.")
	}

	prod, err := h.prodsRepo.GetByID(ctx, *item.ProductID)
	if err != nil || prod.FilePath == "" {
		return c.String(http.StatusNotFound, "File digital belum diunggah oleh admin.")
	}

	fullPath := prod.FilePath
	if !filepath.IsAbs(fullPath) {
		fullPath = filepath.Join(h.cfg.Files.UploadDir, fullPath)
	}

	if _, err := os.Stat(fullPath); os.IsNotExist(err) {
		return c.String(http.StatusNotFound, "File digital tidak ditemukan di server.")
	}

	_ = h.ordersRepo.IncrementDownloadCount(ctx, item.ID)
	_ = h.ordersRepo.RecordDownload(ctx, item.ID, c.RealIP(), c.Request().UserAgent())

	downloadName := prod.FileName
	if downloadName == "" {
		downloadName = filepath.Base(fullPath)
	}

	return c.Attachment(fullPath, downloadName)
}
