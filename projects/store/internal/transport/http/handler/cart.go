package handler

import (
	"net/http"
	"strconv"
	"time"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/service"
)

type CartHandler struct {
	cartSvc *service.CartService
	catalog *service.CatalogService
}

func NewCartHandler(cartSvc *service.CartService, catalog *service.CatalogService) *CartHandler {
	return &CartHandler{cartSvc: cartSvc, catalog: catalog}
}

// Middleware loads the cart from signed cookie and sets it on the Echo context.
func (h *CartHandler) Middleware() echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			cart := h.getCart(c)
			c.Set("cart", cart)
			c.Set("cart_count", cart.ItemCount())
			return next(c)
		}
	}
}

func (h *CartHandler) getCart(c echo.Context) service.Cart {
	cookie, err := c.Cookie(h.cartSvc.CookieName())
	if err != nil || cookie.Value == "" {
		return service.Cart{}
	}
	return h.cartSvc.Decode(cookie.Value)
}

func (h *CartHandler) saveCart(c echo.Context, cart service.Cart) error {
	encoded, err := h.cartSvc.Encode(cart)
	if err != nil {
		return err
	}
	c.SetCookie(&http.Cookie{
		Name:     h.cartSvc.CookieName(),
		Value:    encoded,
		Path:     "/",
		Expires:  time.Now().Add(7 * 24 * time.Hour),
		HttpOnly: true,
		SameSite: http.SameSiteLaxMode,
	})
	return nil
}

// ViewCart renders the basket page.
func (h *CartHandler) ViewCart(c echo.Context) error {
	cart := h.getCart(c)
	return c.Render(http.StatusOK, "pages/cart", map[string]interface{}{
		"Cart": cart,
	})
}

// AddToCart adds one product to the guest cart.
func (h *CartHandler) AddToCart(c echo.Context) error {
	productID, _ := strconv.ParseInt(c.FormValue("product_id"), 10, 64)
	if productID <= 0 {
		return c.Redirect(http.StatusSeeOther, "/cart")
	}

	product, err := h.catalog.GetForAdmin(c.Request().Context(), productID)
	if err != nil || !product.IsActive {
		return c.Redirect(http.StatusSeeOther, "/cart")
	}

	cart := h.getCart(c)
	cart.Add(service.CartLine{
		ProductID:    product.ID,
		Slug:         product.Slug,
		Title:        product.Title,
		PriceCents:   product.PriceCents,
		CoverURL:     product.CoverURL,
		Qty:          1,
		Downloadable: true,
	})

	_ = h.saveCart(c, cart)

	redirect := c.FormValue("redirect")
	if redirect == "" {
		redirect = "/cart"
	}
	return c.Redirect(http.StatusSeeOther, redirect)
}

// UpdateCart modifies the quantity of one item.
func (h *CartHandler) UpdateCart(c echo.Context) error {
	productID, _ := strconv.ParseInt(c.FormValue("product_id"), 10, 64)
	qty, _ := strconv.Atoi(c.FormValue("qty"))

	cart := h.getCart(c)
	cart.SetQty(productID, qty)
	_ = h.saveCart(c, cart)

	return c.Redirect(http.StatusSeeOther, "/cart")
}

// RemoveFromCart removes one line from the cart.
func (h *CartHandler) RemoveFromCart(c echo.Context) error {
	productID, _ := strconv.ParseInt(c.FormValue("product_id"), 10, 64)

	cart := h.getCart(c)
	cart.Remove(productID)
	_ = h.saveCart(c, cart)

	return c.Redirect(http.StatusSeeOther, "/cart")
}

// ClearCart empties the basket.
func (h *CartHandler) ClearCart(c echo.Context) error {
	_ = h.saveCart(c, service.Cart{})
	return c.Redirect(http.StatusSeeOther, "/cart")
}
