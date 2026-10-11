package config

import (
	"testing"
	"time"
)

func TestLoad_ProductionRequiresStrongJWTSecret(t *testing.T) {
	t.Setenv("APP_ENV", "production")
	t.Setenv("JWT_SECRET", "short")

	if _, err := Load(); err == nil {
		t.Fatal("expected error: short JWT_SECRET must be rejected in production")
	}
}

func TestLoad_DevAllowsMissingSecret(t *testing.T) {
	t.Setenv("APP_ENV", "development")
	t.Setenv("JWT_SECRET", "")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("unexpected error in dev mode: %v", err)
	}
	if cfg.Auth.JWTSecret == "" {
		t.Fatal("dev mode should substitute an insecure default rather than leave it empty")
	}
}

func TestListenAddr(t *testing.T) {
	t.Setenv("HTTP_HOST", "127.0.0.1")
	t.Setenv("HTTP_PORT", "7575")

	cfg, _ := Load()
	if got := cfg.App.ListenAddr(); got != "127.0.0.1:7575" {
		t.Errorf("ListenAddr = %q, want 127.0.0.1:7575", got)
	}
}

func TestRefreshMustOutliveAccess(t *testing.T) {
	t.Setenv("JWT_ACCESS_TTL", "24h")
	t.Setenv("JWT_REFRESH_TTL", "1h")

	if _, err := Load(); err == nil {
		t.Fatal("expected error: refresh TTL shorter than access TTL")
	}
}

func TestDurationsParse(t *testing.T) {
	t.Setenv("GOPAY_QR_EXPIRY", "20m")
	t.Setenv("GOPAY_POLL_INTERVAL", "2s")

	cfg, err := Load()
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if cfg.GoPay.QRExpiry != 20*time.Minute {
		t.Errorf("QRExpiry = %v, want 20m", cfg.GoPay.QRExpiry)
	}
	if cfg.GoPay.PollInterval != 2*time.Second {
		t.Errorf("PollInterval = %v, want 2s", cfg.GoPay.PollInterval)
	}
}
