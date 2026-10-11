package admin

import (
	"net/http"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/service"
)

type SettingsAdminHandler struct {
	settingsSvc *service.SettingsService
}

func NewSettingsAdminHandler(settingsSvc *service.SettingsService) *SettingsAdminHandler {
	return &SettingsAdminHandler{settingsSvc: settingsSvc}
}

func (h *SettingsAdminHandler) Index(c echo.Context) error {
	ctx := c.Request().Context()
	settings, err := h.settingsSvc.All(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat pengaturan: "+err.Error())
	}

	return c.Render(http.StatusOK, "admin/settings", map[string]interface{}{
		"Settings": settings,
		"Success":  c.QueryParam("success"),
		"Error":    "",
	})
}

func (h *SettingsAdminHandler) Update(c echo.Context) error {
	ctx := c.Request().Context()
	values := map[string]string{
		service.SettingStoreName:    c.FormValue("store_name"),
		service.SettingStoreTagline: c.FormValue("store_tagline"),
		service.SettingContactEmail: c.FormValue("contact_email"),
		service.SettingFooterNote:   c.FormValue("footer_note"),
		service.SettingMaintenance:  c.FormValue("maintenance_mode"),
	}

	if err := h.settingsSvc.Save(ctx, values, nil); err != nil {
		all, _ := h.settingsSvc.All(ctx)
		return c.Render(http.StatusBadRequest, "admin/settings", map[string]interface{}{
			"Settings": all,
			"Success":  "",
			"Error":    "Gagal menyimpan: " + err.Error(),
		})
	}

	return c.Redirect(http.StatusSeeOther, "/admin/settings?success=1")
}
