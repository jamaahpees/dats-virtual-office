package admin

import (
	"fmt"
	"net/http"
	"strconv"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/service"
	"store.hanzserver.online/internal/store"
)

type OrderAdminHandler struct {
	orderSvc   *service.OrderService
	ordersRepo *store.OrderRepo
}

func NewOrderAdminHandler(orderSvc *service.OrderService, ordersRepo *store.OrderRepo) *OrderAdminHandler {
	return &OrderAdminHandler{
		orderSvc:   orderSvc,
		ordersRepo: ordersRepo,
	}
}

// List renders the admin orders management page.
func (h *OrderAdminHandler) List(c echo.Context) error {
	ctx := c.Request().Context()
	status := c.QueryParam("status")
	page, _ := strconv.Atoi(c.QueryParam("page"))
	if page < 1 {
		page = 1
	}

	filter := store.OrderFilter{
		Status:  status,
		Page:    page,
		PerPage: 20,
	}

	orders, err := h.ordersRepo.List(ctx, filter)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal mengambil daftar pesanan: "+err.Error())
	}

	total, _ := h.ordersRepo.Count(ctx, filter)
	totalPages := (total + filter.PerPage - 1) / filter.PerPage
	if totalPages < 1 {
		totalPages = 1
	}

	return c.Render(http.StatusOK, "admin/orders", map[string]interface{}{
		"Orders":      orders,
		"Status":      status,
		"Page":        page,
		"TotalPages":  totalPages,
		"TotalOrders": total,
	})
}

// Detail renders full information and actions for one order.
func (h *OrderAdminHandler) Detail(c echo.Context) error {
	ctx := c.Request().Context()
	code := c.Param("code")

	order, err := h.orderSvc.GetWithItems(ctx, code)
	if err != nil {
		return c.String(http.StatusNotFound, "Pesanan tidak ditemukan.")
	}

	return c.Render(http.StatusOK, "admin/order_detail", map[string]interface{}{
		"Order": order,
	})
}

// ManualConfirm marks order as paid from admin panel.
func (h *OrderAdminHandler) ManualConfirm(c echo.Context) error {
	ctx := c.Request().Context()
	id, err := strconv.ParseInt(c.Param("id"), 10, 64)
	if err != nil {
		return c.String(http.StatusBadRequest, "ID tidak valid.")
	}

	adminUser, ok := c.Get("auth_user").(domain.Admin)
	adminName := "Admin"
	if ok && adminUser.Name != "" {
		adminName = adminUser.Name
	}

	if err := h.orderSvc.ManualConfirm(ctx, id, adminName); err != nil {
		return c.String(http.StatusInternalServerError, "Gagal konfirmasi manual: "+err.Error())
	}

	return c.Redirect(http.StatusSeeOther, fmt.Sprintf("/admin/orders"))
}

// ResendEmail triggers download email resend.
func (h *OrderAdminHandler) ResendEmail(c echo.Context) error {
	ctx := c.Request().Context()
	code := c.Param("code")

	if err := h.orderSvc.ResendEmail(ctx, code); err != nil {
		return c.String(http.StatusInternalServerError, "Gagal kirim ulang email: "+err.Error())
	}

	return c.Redirect(http.StatusSeeOther, fmt.Sprintf("/admin/orders/%s", code))
}
