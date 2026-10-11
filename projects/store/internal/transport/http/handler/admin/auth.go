package admin

import (
	"net/http"
	"time"

	"github.com/labstack/echo/v4"
	"store.hanzserver.online/internal/auth"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/service"
)

type AuthHandler struct {
	adminSvc *service.AdminService
	jwt      *auth.JWTService
	cfg      config.Config
}

func NewAuthHandler(adminSvc *service.AdminService, jwt *auth.JWTService, cfg config.Config) *AuthHandler {
	return &AuthHandler{adminSvc: adminSvc, jwt: jwt, cfg: cfg}
}

// LoginPage renders the login form.
func (h *AuthHandler) LoginPage(c echo.Context) error {
	// If already authenticated, redirect straight to dashboard
	if cookie, err := c.Cookie("access_token"); err == nil && cookie.Value != "" {
		if _, err := h.jwt.Verify(cookie.Value); err == nil {
			return c.Redirect(http.StatusSeeOther, "/admin")
		}
	}

	return c.Render(http.StatusOK, "admin/login", map[string]interface{}{
		"Email": c.QueryParam("email"),
		"Error": "",
	})
}

// Login authenticates credentials and sets HTTP-only session cookies.
func (h *AuthHandler) Login(c echo.Context) error {
	ctx := c.Request().Context()
	email := c.FormValue("email")
	password := c.FormValue("password")

	admin, access, refresh, err := h.adminSvc.Login(ctx, h.jwt, email, password)
	if err != nil {
		return c.Render(http.StatusOK, "admin/login", map[string]interface{}{
			"Email": email,
			"Error": "Email atau kata sandi tidak valid.",
		})
	}
	_ = admin

	// Set auth cookies
	c.SetCookie(&http.Cookie{
		Name:     "access_token",
		Value:    access,
		Path:     "/",
		Expires:  time.Now().Add(h.cfg.Auth.JWTAccessTTL),
		HttpOnly: true,
		Secure:   h.cfg.Auth.CookieSecure,
		SameSite: http.SameSiteLaxMode,
	})

	c.SetCookie(&http.Cookie{
		Name:     "refresh_token",
		Value:    refresh,
		Path:     "/",
		Expires:  time.Now().Add(h.cfg.Auth.JWTRefreshTTL),
		HttpOnly: true,
		Secure:   h.cfg.Auth.CookieSecure,
		SameSite: http.SameSiteLaxMode,
	})

	return c.Redirect(http.StatusSeeOther, "/admin")
}

// Logout clears tokens and redirects to the login screen.
func (h *AuthHandler) Logout(c echo.Context) error {
	c.SetCookie(&http.Cookie{
		Name:     "access_token",
		Value:    "",
		Path:     "/",
		Expires:  time.Unix(0, 0),
		HttpOnly: true,
		MaxAge:   -1,
	})
	c.SetCookie(&http.Cookie{
		Name:     "refresh_token",
		Value:    "",
		Path:     "/",
		Expires:  time.Unix(0, 0),
		HttpOnly: true,
		MaxAge:   -1,
	})
	return c.Redirect(http.StatusSeeOther, "/admin/login")
}
