package admin

import (
	"fmt"
	"net/http"
	"time"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/service"
)

type ReportAdminHandler struct {
	reportSvc *service.ReportService
}

func NewReportAdminHandler(reportSvc *service.ReportService) *ReportAdminHandler {
	return &ReportAdminHandler{reportSvc: reportSvc}
}

func (h *ReportAdminHandler) Index(c echo.Context) error {
	ctx := c.Request().Context()
	view, err := h.reportSvc.View(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat laporan: "+err.Error())
	}

	return c.Render(http.StatusOK, "admin/reports", map[string]interface{}{
		"Stats":  view.Stats,
		"Recent": view.Recent,
		"Daily":  view.DailyRevenue,
		"Top":    view.TopProducts,
	})
}

func (h *ReportAdminHandler) ExportCSV(c echo.Context) error {
	ctx := c.Request().Context()
	from := time.Now().AddDate(0, -1, 0)
	to := time.Now().AddDate(0, 0, 1)

	csvContent, err := h.reportSvc.SalesCSV(ctx, from, to)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal export CSV: "+err.Error())
	}

	c.Response().Header().Set(echo.HeaderContentType, "text/csv; charset=utf-8")
	c.Response().Header().Set(echo.HeaderContentDisposition, fmt.Sprintf("attachment; filename=laporan-penjualan-%s.csv", time.Now().Format("2006-01-02")))
	return c.String(http.StatusOK, csvContent)
}
