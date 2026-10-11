package handler

import (
	"errors"
	"net/http"
	"strconv"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/service"
)

type StorefrontHandler struct {
	catalog *service.CatalogService
}

func NewStorefrontHandler(catalog *service.CatalogService) *StorefrontHandler {
	return &StorefrontHandler{catalog: catalog}
}

// Home renders the landing page with featured products and categories.
func (h *StorefrontHandler) Home(c echo.Context) error {
	ctx := c.Request().Context()
	homeView, err := h.catalog.Home(ctx)
	if err != nil {
		return c.Render(http.StatusOK, "pages/home", map[string]interface{}{
			"Featured":   nil,
			"Categories": nil,
		})
	}

	return c.Render(http.StatusOK, "pages/home", homeView)
}

// Catalog renders the searchable, filterable catalog.
func (h *StorefrontHandler) Catalog(c echo.Context) error {
	ctx := c.Request().Context()
	query := c.QueryParam("q")
	catSlug := c.QueryParam("kategori")
	sort := c.QueryParam("sort")
	page, _ := strconv.Atoi(c.QueryParam("page"))
	if page < 1 {
		page = 1
	}

	catalogPage, err := h.catalog.List(ctx, query, catSlug, sort, page)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat katalog: "+err.Error())
	}

	return c.Render(http.StatusOK, "pages/catalog", catalogPage)
}

// ProductDetail renders one product by its slug.
func (h *StorefrontHandler) ProductDetail(c echo.Context) error {
	ctx := c.Request().Context()
	slug := c.Param("slug")

	product, err := h.catalog.GetBySlug(ctx, slug)
	if err != nil {
		if errors.Is(err, domain.ErrProductNotFound) || errors.Is(err, domain.ErrProductInactive) {
			return echo.NewHTTPError(http.StatusNotFound, "Produk tidak ditemukan atau tidak aktif")
		}
		return c.String(http.StatusInternalServerError, "Gagal memuat detail produk")
	}

	return c.Render(http.StatusOK, "pages/product_detail", map[string]interface{}{
		"Product": product,
	})
}

// StaticPage helper for static informational pages.
func (h *StorefrontHandler) StaticPage(pageKey, title, subtitle string) echo.HandlerFunc {
	return func(c echo.Context) error {
		return c.Render(http.StatusOK, "pages/static", map[string]interface{}{
			"PageKey":  pageKey,
			"Title":    title,
			"Subtitle": subtitle,
		})
	}
}
