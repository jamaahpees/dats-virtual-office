package admin

import (
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"time"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/service"
)

type ProductHandler struct {
	catalog *service.CatalogService
	cfg     config.Config
}

func NewProductHandler(catalog *service.CatalogService, cfg config.Config) *ProductHandler {
	return &ProductHandler{catalog: catalog, cfg: cfg}
}

// List renders the product index table.
func (h *ProductHandler) List(c echo.Context) error {
	ctx := c.Request().Context()
	products, err := h.catalog.AdminList(ctx, 1)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat produk: "+err.Error())
	}

	return c.Render(http.StatusOK, "admin/products", map[string]interface{}{
		"Products": products,
	})
}

// NewForm renders the form to create a new product.
func (h *ProductHandler) NewForm(c echo.Context) error {
	ctx := c.Request().Context()
	cats, err := h.catalog.Categories(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat kategori")
	}

	return c.Render(http.StatusOK, "admin/product_form", map[string]interface{}{
		"IsEdit":              false,
		"Product":             nil,
		"Categories":          cats,
		"CurrentCategorySlug": "",
		"Error":               "",
	})
}

// Create processes the creation form and file upload.
func (h *ProductHandler) Create(c echo.Context) error {
	ctx := c.Request().Context()
	title := c.FormValue("title")
	desc := c.FormValue("description")
	coverURL := c.FormValue("cover_url")
	catSlug := c.FormValue("category_slug")
	price, _ := strconv.ParseInt(c.FormValue("price"), 10, 64)
	origPrice, _ := strconv.ParseInt(c.FormValue("original_price"), 10, 64)
	stock, _ := strconv.Atoi(c.FormValue("stock"))
	maxDown, _ := strconv.Atoi(c.FormValue("max_downloads"))
	if maxDown < 1 {
		maxDown = 5
	}
	expHours, _ := strconv.Atoi(c.FormValue("download_expiry_hours"))
	if expHours < 1 {
		expHours = 72
	}
	isActive := c.FormValue("is_active") == "1"
	isFeatured := c.FormValue("is_featured") == "1"

	// Handle file upload if provided
	var filePath, fileName string
	var fileSize int64
	file, err := c.FormFile("digital_file")
	if err == nil {
		src, err := file.Open()
		if err == nil {
			defer src.Close()
			uploadDir := h.cfg.Files.UploadDir
			_ = os.MkdirAll(uploadDir, 0755)

			ext := filepath.Ext(file.Filename)
			fileName = file.Filename
			fileSize = file.Size
			relPath := fmt.Sprintf("%d_%s%s", time.Now().UnixNano(), "file", ext)
			dstPath := filepath.Join(uploadDir, relPath)

			dst, err := os.Create(dstPath)
			if err == nil {
				defer dst.Close()
				if _, err = io.Copy(dst, src); err == nil {
					filePath = relPath
				}
			}
		}
	}

	input := service.ProductInput{
		Title:               title,
		Description:         desc,
		CoverURL:            coverURL,
		PriceCents:          price,
		OriginalPriceCents:  origPrice,
		CategorySlug:        catSlug,
		IsFeatured:          isFeatured,
		IsActive:            isActive,
		Stock:               stock,
		MaxDownloads:        maxDown,
		DownloadExpiryHours: expHours,
		FilePath:            filePath,
		FileSizeBytes:       fileSize,
		FileName:            fileName,
	}

	_, err = h.catalog.Create(ctx, input)
	if err != nil {
		cats, _ := h.catalog.Categories(ctx)
		return c.Render(http.StatusOK, "admin/product_form", map[string]interface{}{
			"IsEdit":              false,
			"Product":             input,
			"Categories":          cats,
			"CurrentCategorySlug": catSlug,
			"Error":               "Gagal membuat produk: " + err.Error(),
		})
	}

	return c.Redirect(http.StatusSeeOther, "/admin/products")
}

// EditForm renders the edit form for an existing product.
func (h *ProductHandler) EditForm(c echo.Context) error {
	ctx := c.Request().Context()
	id, _ := strconv.ParseInt(c.Param("id"), 10, 64)

	product, err := h.catalog.GetForAdmin(ctx, id)
	if err != nil {
		return echo.NewHTTPError(http.StatusNotFound, "Produk tidak ditemukan")
	}

	cats, err := h.catalog.Categories(ctx)
	if err != nil {
		return c.String(http.StatusInternalServerError, "Gagal memuat kategori")
	}

	var curCatSlug string
	if product.CategoryID != nil {
		for _, cat := range cats {
			if cat.ID == *product.CategoryID {
				curCatSlug = cat.Slug
				break
			}
		}
	}

	return c.Render(http.StatusOK, "admin/product_form", map[string]interface{}{
		"IsEdit":              true,
		"Product":             product,
		"Categories":          cats,
		"CurrentCategorySlug": curCatSlug,
		"Error":               "",
	})
}

// Update processes changes to a product.
func (h *ProductHandler) Update(c echo.Context) error {
	ctx := c.Request().Context()
	id, _ := strconv.ParseInt(c.Param("id"), 10, 64)

	title := c.FormValue("title")
	desc := c.FormValue("description")
	coverURL := c.FormValue("cover_url")
	catSlug := c.FormValue("category_slug")
	price, _ := strconv.ParseInt(c.FormValue("price"), 10, 64)
	origPrice, _ := strconv.ParseInt(c.FormValue("original_price"), 10, 64)
	stock, _ := strconv.Atoi(c.FormValue("stock"))
	maxDown, _ := strconv.Atoi(c.FormValue("max_downloads"))
	if maxDown < 1 {
		maxDown = 5
	}
	expHours, _ := strconv.Atoi(c.FormValue("download_expiry_hours"))
	if expHours < 1 {
		expHours = 72
	}
	isActive := c.FormValue("is_active") == "1"
	isFeatured := c.FormValue("is_featured") == "1"

	var filePath, fileName string
	var fileSize int64
	file, err := c.FormFile("digital_file")
	if err == nil {
		src, err := file.Open()
		if err == nil {
			defer src.Close()
			uploadDir := h.cfg.Files.UploadDir
			_ = os.MkdirAll(uploadDir, 0755)

			ext := filepath.Ext(file.Filename)
			fileName = file.Filename
			fileSize = file.Size
			relPath := fmt.Sprintf("%d_%s%s", time.Now().UnixNano(), "file", ext)
			dstPath := filepath.Join(uploadDir, relPath)

			dst, err := os.Create(dstPath)
			if err == nil {
				defer dst.Close()
				if _, err = io.Copy(dst, src); err == nil {
					filePath = relPath
				}
			}
		}
	}

	input := service.ProductInput{
		Title:               title,
		Description:         desc,
		CoverURL:            coverURL,
		PriceCents:          price,
		OriginalPriceCents:  origPrice,
		CategorySlug:        catSlug,
		IsFeatured:          isFeatured,
		IsActive:            isActive,
		Stock:               stock,
		MaxDownloads:        maxDown,
		DownloadExpiryHours: expHours,
		FilePath:            filePath,
		FileSizeBytes:       fileSize,
		FileName:            fileName,
	}

	_, err = h.catalog.Update(ctx, id, input)
	if err != nil {
		cats, _ := h.catalog.Categories(ctx)
		return c.Render(http.StatusOK, "admin/product_form", map[string]interface{}{
			"IsEdit":              true,
			"Product":             input,
			"Categories":          cats,
			"CurrentCategorySlug": catSlug,
			"Error":               "Gagal memperbarui produk: " + err.Error(),
		})
	}

	return c.Redirect(http.StatusSeeOther, "/admin/products")
}

// Delete removes a product.
func (h *ProductHandler) Delete(c echo.Context) error {
	ctx := c.Request().Context()
	id, _ := strconv.ParseInt(c.Param("id"), 10, 64)

	_ = h.catalog.Delete(ctx, id)
	return c.Redirect(http.StatusSeeOther, "/admin/products")
}
