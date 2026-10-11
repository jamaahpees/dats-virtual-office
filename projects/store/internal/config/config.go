package config

import (
	"errors"
	"fmt"
	"log/slog"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/joho/godotenv"
)

// Config is the resolved application configuration. All fields are safe to read
// concurrently after Load returns.
type Config struct {
	App   AppConfig
	DB    DBConfig
	Auth  AuthConfig
	Email EmailConfig
	GoPay GoPayConfig
	Files FileConfig
}

type AppConfig struct {
	Env             string
	Name            string
	Host            string
	Port            string
	PublicURL       string
	MaintenanceMode bool
}

// ListenAddr is the host:port the HTTP server binds to.
func (a AppConfig) ListenAddr() string { return fmt.Sprintf("%s:%s", a.Host, a.Port) }

// IsProduction reports whether production-only hardening should be applied.
func (a AppConfig) IsProduction() bool { return strings.EqualFold(a.Env, "production") }

type DBConfig struct {
	Path string
}

type AuthConfig struct {
	JWTSecret      string
	JWTAccessTTL   time.Duration
	JWTRefreshTTL  time.Duration
	CookieSecure   bool
	BootstrapEmail string
	BootstrapPass  string
}

type EmailConfig struct {
	Host, Port, User, Pass, From string
	Enabled                      bool
}

type GoPayConfig struct {
	APIBase      string
	APIKey       string
	MerchantID   string
	QRISStatic   string
	Mock         bool
	QRExpiry     time.Duration
	PollInterval time.Duration
	Enabled      bool
}

type FileConfig struct {
	UploadDir   string
	MaxUploadMB int64
}

// Load reads .env (if present) plus the real environment and returns a validated Config.
func Load() (Config, error) {
	if err := godotenv.Load(); err != nil && !errors.Is(err, os.ErrNotExist) {
		slog.Warn("could not read .env, continuing with environment only", "err", err)
	}

	cfg := Config{
		App: AppConfig{
			Env:             getenv("APP_ENV", "development"),
			Name:            getenv("APP_NAME", "Hanzstore"),
			Host:            getenv("HTTP_HOST", "127.0.0.1"),
			Port:            getenv("HTTP_PORT", "7575"),
			PublicURL:       strings.TrimRight(getenv("PUBLIC_URL", "http://localhost:7575"), "/"),
			MaintenanceMode: getbool("MAINTENANCE_MODE", false),
		},
		DB: DBConfig{
			Path: getenv("DB_PATH", "./data/store.db"),
		},
		Auth: AuthConfig{
			JWTSecret:      getenv("JWT_SECRET", ""),
			JWTAccessTTL:   getduration("JWT_ACCESS_TTL", 15*time.Minute),
			JWTRefreshTTL:  getduration("JWT_REFRESH_TTL", 168*time.Hour),
			CookieSecure:   getbool("COOKIE_SECURE", false),
			BootstrapEmail: getenv("ADMIN_EMAIL", "admin@hanzserver.online"),
			BootstrapPass:  getenv("ADMIN_PASSWORD", ""),
		},
		Email: EmailConfig{
			Host:    getenv("SMTP_HOST", ""),
			Port:    getenv("SMTP_PORT", "587"),
			User:    getenv("SMTP_USER", ""),
			Pass:    getenv("SMTP_PASS", ""),
			From:    getenv("SMTP_FROM", ""),
			Enabled: getbool("SMTP_ENABLED", getenv("SMTP_HOST", "") != ""),
		},
		GoPay: GoPayConfig{
			APIBase:      strings.TrimRight(getenv("GOPAY_API_BASE", "https://api.gopay-v2.co.id"), "/"),
			APIKey:       getenv("GOPAY_API_KEY", ""),
			MerchantID:   getenv("GOPAY_MERCHANT_ID", ""),
			QRISStatic:   getenv("GOPAY_QRIS_STATIC", ""),
			Mock:         getbool("GOPAY_MOCK", false),
			QRExpiry:     getduration("GOPAY_QR_EXPIRY", 15*time.Minute),
			PollInterval: getduration("GOPAY_POLL_INTERVAL", 3*time.Second),
		},
		Files: FileConfig{
			UploadDir:   getenv("UPLOAD_DIR", "./data/files"),
			MaxUploadMB: getint64("MAX_UPLOAD_MB", 100),
		},
	}

	cfg.GoPay.Enabled = cfg.GoPay.APIKey != "" && cfg.GoPay.MerchantID != ""

	if err := cfg.validate(); err != nil {
		return Config{}, fmt.Errorf("invalid configuration: %w", err)
	}
	return cfg, nil
}

// validate enforces the invariants the rest of the code assumes.
func (c *Config) validate() error {
	var problems []string

	if c.App.Name == "" {
		problems = append(problems, "APP_NAME must not be empty")
	}
	if c.App.PublicURL == "" {
		problems = append(problems, "PUBLIC_URL must not be empty")
	}
	if c.DB.Path == "" {
		problems = append(problems, "DB_PATH must not be empty")
	}

	if c.Auth.JWTSecret == "" {
		if c.App.IsProduction() {
			problems = append(problems, "JWT_SECRET is required in production (32+ random bytes)")
		} else {
			slog.Warn("JWT_SECRET unset — using insecure dev default. Never ship this.")
			c.Auth.JWTSecret = "insecure-dev-secret-change-me"
		}
	} else if len(c.Auth.JWTSecret) < 32 && c.App.IsProduction() {
		problems = append(problems, "JWT_SECRET must be at least 32 bytes in production")
	}

	if c.Auth.JWTAccessTTL <= 0 || c.Auth.JWTRefreshTTL <= 0 {
		problems = append(problems, "JWT_ACCESS_TTL and JWT_REFRESH_TTL must be positive durations")
	}
	if c.Auth.JWTRefreshTTL <= c.Auth.JWTAccessTTL {
		problems = append(problems, "JWT_REFRESH_TTL must be longer than JWT_ACCESS_TTL")
	}

	if c.Files.MaxUploadMB <= 0 {
		problems = append(problems, "MAX_UPLOAD_MB must be positive")
	}

	if !c.GoPay.Mock && !c.GoPay.Enabled {
		slog.Warn("GoPay not configured (no API key/merchant) and GOPAY_MOCK=false — " +
			"checkout will only support manual confirmation")
	}

	if len(problems) > 0 {
		return fmt.Errorf("%s", strings.Join(problems, "; "))
	}
	return nil
}

// --- env helpers -----------------------------------------------------------

func getenv(key, fallback string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return fallback
}

func getbool(key string, fallback bool) bool {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		if b, err := strconv.ParseBool(v); err == nil {
			return b
		}
		slog.Warn("invalid bool, using fallback", "key", key, "value", v, "fallback", fallback)
	}
	return fallback
}

func getint64(key string, fallback int64) int64 {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		if n, err := strconv.ParseInt(v, 10, 64); err == nil {
			return n
		}
		slog.Warn("invalid int64, using fallback", "key", key, "value", v, "fallback", fallback)
	}
	return fallback
}

func getduration(key string, fallback time.Duration) time.Duration {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		if d, err := time.ParseDuration(v); err == nil {
			return d
		}
		slog.Warn("invalid duration, using fallback", "key", key, "value", v, "fallback", fallback)
	}
	return fallback
}
