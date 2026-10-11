package admin

import (
	"net/http"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/service"
)

type DashboardHandler struct {
	reportSvc *service.ReportService
	catalog   *service.CatalogService
}

func NewDashboardHandler(reportSvc *service.ReportService, catalog *service.CatalogService) *DashboardHandler {
	return &DashboardHandler{reportSvc: reportSvc, catalog: catalog}
}

// Index renders the dashboard metrics and recent orders.
func (h *DashboardHandler) Index(c echo.Context) error {
	ctx := c.Request().Context()

	view, err := h.reportSvc.View(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat dashboard: "+err.Error())
	}
	cats, _ := h.catalog.Categories(ctx)
	featured, _ := h.catalog.Home(ctx)

	return c.Render(http.StatusOK, "admin/dashboard", map[string]interface{}{
		"Revenue":          view.Stats.MonthRevenueCents,
		"OrderCount":       view.Stats.MonthOrders,
		"ProductCount":     view.Stats.ActiveProducts,
		"CategoryCount":    len(cats),
		"RecentOrders":     view.Recent,
		"FeaturedProducts": featured.Featured,
	})
}
