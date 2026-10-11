package admin

import (
	"net/http"
	"strings"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/service"
)

type CategoryHandler struct {
	catalog *service.CatalogService
}

func NewCategoryHandler(catalog *service.CatalogService) *CategoryHandler {
	return &CategoryHandler{catalog: catalog}
}

// List renders the categories table and new-category form.
func (h *CategoryHandler) List(c echo.Context) error {
	ctx := c.Request().Context()
	cats, err := h.catalog.Categories(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat kategori")
	}

	return c.Render(http.StatusOK, "admin/categories", map[string]interface{}{
		"Categories": cats,
		"Error":      "",
	})
}

// Create inserts a new category into the database.
func (h *CategoryHandler) Create(c echo.Context) error {
	ctx := c.Request().Context()
	name := strings.TrimSpace(c.FormValue("name"))
	desc := strings.TrimSpace(c.FormValue("description"))

	if name == "" {
		cats, _ := h.catalog.Categories(ctx)
		return c.Render(http.StatusOK, "admin/categories", map[string]interface{}{
			"Categories": cats,
			"Error":      "Nama kategori tidak boleh kosong.",
		})
	}

	_, err := h.catalog.CreateCategory(ctx, name, desc)
	if err != nil {
		cats, _ := h.catalog.Categories(ctx)
		return c.Render(http.StatusOK, "admin/categories", map[string]interface{}{
			"Categories": cats,
			"Error":      "Gagal membuat kategori: " + err.Error(),
		})
	}

	return c.Redirect(http.StatusSeeOther, "/admin/categories")
}
