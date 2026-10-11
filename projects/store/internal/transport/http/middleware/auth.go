// Package middleware contains Echo middlewares shared by the storefront and
// admin routes.
package middleware

import (
	"net/http"
	"strings"

	"github.com/labstack/echo/v4"

	"store.hanzserver.online/internal/auth"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// Context keys used to stash the authenticated admin on the request.
const (
	ContextAdmin  = "admin"
	ContextClaims = "claims"
)

// AuthRequired rejects requests without a valid access token and loads the
// admin row into the echo context ("admin") for downstream handlers.
func AuthRequired(jwt *auth.JWTService, admins *store.AdminRepo) echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			token := extractToken(c)
			if token == "" {
				return echo.NewHTTPError(http.StatusUnauthorized, "login diperlukan")
			}

			claims, err := jwt.Verify(token)
			if err != nil {
				return echo.NewHTTPError(http.StatusUnauthorized, "sesi berakhir, silakan login lagi")
			}
			if claims.TokenType != "access" {
				return echo.NewHTTPError(http.StatusUnauthorized, "token tidak valid")
			}

			admin, err := admins.GetByID(c.Request().Context(), claims.AdminID)
			if err != nil || !admin.IsActive {
				return echo.NewHTTPError(http.StatusUnauthorized, "akun tidak ditemukan atau nonaktif")
			}

			c.Set(ContextAdmin, admin)
			c.Set(ContextClaims, claims)
			return next(c)
		}
	}
}

// RequireRole allows only the listed roles past this point.
func RequireRole(roles ...domain.Role) echo.MiddlewareFunc {
	allowed := make(map[domain.Role]struct{}, len(roles))
	for _, r := range roles {
		allowed[r] = struct{}{}
	}
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			admin, ok := c.Get(ContextAdmin).(domain.Admin)
			if !ok {
				return echo.NewHTTPError(http.StatusUnauthorized, "login diperlukan")
			}
			if _, ok := allowed[admin.Role]; !ok {
				return echo.NewHTTPError(http.StatusForbidden, "hak akses tidak cukup")
			}
			return next(c)
		}
	}
}

// AdminFromContext returns the authenticated admin, or false if absent.
func AdminFromContext(c echo.Context) (domain.Admin, bool) {
	admin, ok := c.Get(ContextAdmin).(domain.Admin)
	return admin, ok
}

// extractToken pulls the bearer token from the Authorization header, then
// falls back to a cookie so server-rendered pages work without JS.
func extractToken(c echo.Context) string {
	authHeader := c.Request().Header.Get("Authorization")
	if strings.HasPrefix(authHeader, "Bearer ") {
		return strings.TrimPrefix(authHeader, "Bearer ")
	}
	if authHeader != "" {
		return authHeader
	}
	if cookie, err := c.Cookie("access_token"); err == nil && cookie.Value != "" {
		return cookie.Value
	}
	return ""
}
