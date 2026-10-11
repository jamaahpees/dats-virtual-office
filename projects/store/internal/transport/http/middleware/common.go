package middleware

import (
	"fmt"
	"log/slog"
	"net/http"
	"runtime/debug"
	"sync"
	"time"

	"github.com/labstack/echo/v4"
)

// Recover catches panics, logs the stack, and returns a clean 500 so a bug in
// one request never takes down the whole process.
func Recover() echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			defer func() {
				if r := recover(); r != nil {
					stack := debug.Stack()
					slog.Error("panic recovered",
						"error", fmt.Sprint(r),
						"path", c.Path(),
						"method", c.Request().Method,
						"stack", string(stack))
					_ = c.JSON(http.StatusInternalServerError, map[string]string{
						"error": "internal server error",
					})
				}
			}()
			return next(c)
		}
	}
}

// SecurityHeaders sets conservative defaults for a storefront handling payments.
func SecurityHeaders() echo.MiddlewareFunc {
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			h := c.Response().Header()
			h.Set("X-Content-Type-Options", "nosniff")
			h.Set("X-Frame-Options", "DENY")
			h.Set("Referrer-Policy", "strict-origin-when-cross-origin")
			h.Set("X-XSS-Protection", "1; mode=block")
			return next(c)
		}
	}
}

// CORS allows the (optional) separate frontend or mobile client to call /api.
func CORS(allowedOrigins []string) echo.MiddlewareFunc {
	allowed := make(map[string]struct{}, len(allowedOrigins))
	for _, o := range allowedOrigins {
		allowed[o] = struct{}{}
	}
	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			origin := c.Request().Header.Get("Origin")
			if _, ok := allowed[origin]; ok {
				c.Response().Header().Set("Access-Control-Allow-Origin", origin)
				c.Response().Header().Set("Access-Control-Allow-Credentials", "true")
				c.Response().Header().Set("Access-Control-Allow-Methods",
					"GET, POST, PUT, DELETE, OPTIONS")
				c.Response().Header().Set("Access-Control-Allow-Headers",
					"Content-Type, Authorization, X-CSRF-Token")
			}
			if c.Request().Method == http.MethodOptions {
				return c.NoContent(http.StatusNoContent)
			}
			return next(c)
		}
	}
}

// RateLimiter is a minimal fixed-window limiter keyed by IP. It protects the
// checkout and login endpoints from brute-force and abuse without pulling in
// Redis or a third-party middleware.
type RateLimiter struct {
	limit  int
	window int64 // seconds
}

func NewRateLimiter(limit int, windowSeconds int64) *RateLimiter {
	return &RateLimiter{limit: limit, window: windowSeconds}
}

func (rl *RateLimiter) Middleware() echo.MiddlewareFunc {
	type entry struct {
		count   int
		expires int64
	}
	var buckets = make(map[string]*entry)
	var mu sync.Mutex

	return func(next echo.HandlerFunc) echo.HandlerFunc {
		return func(c echo.Context) error {
			ip := c.RealIP()
			mu.Lock()
			now := time.Now().Unix()
			e, ok := buckets[ip]
			if !ok || now >= e.expires {
				buckets[ip] = &entry{count: 1, expires: now + rl.window}
				mu.Unlock()
				return next(c)
			}
			e.count++
			if e.count > rl.limit {
				mu.Unlock()
				return echo.NewHTTPError(http.StatusTooManyRequests,
					"terlalu banyak permintaan, coba lagi nanti")
			}
			mu.Unlock()
			return next(c)
		}
	}
}
