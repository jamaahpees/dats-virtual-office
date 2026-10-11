package main

import (
	"context"
	"fmt"
	"log/slog"
	"os"
	"os/signal"
	"syscall"
	"time"

	"store.hanzserver.online/internal/adapter/email"
	"store.hanzserver.online/internal/adapter/payment/mock"
	"store.hanzserver.online/internal/auth"
	"store.hanzserver.online/internal/config"
	"store.hanzserver.online/internal/service"
	"store.hanzserver.online/internal/store"
	"store.hanzserver.online/internal/transport/http/handler"

	"github.com/labstack/echo/v4"
	"github.com/labstack/echo/v4/middleware"
)

func main() {
	cfg, err := config.Load()
	if err != nil {
		slog.Error("failed to load config", "err", err)
		os.Exit(1)
	}

	// Setup DB
	db, err := store.Open(context.Background(), cfg.DB.Path)
	if err != nil {
		slog.Error("failed to open database", "err", err)
		os.Exit(1)
	}
	defer db.Close()

	repos := service.Repos{
		Products:   store.NewProductRepo(db),
		Categories: store.NewCategoryRepo(db),
		Orders:     store.NewOrderRepo(db),
		Admins:     store.NewAdminRepo(db),
		Settings:   store.NewSettingsRepo(db),
		Reports:    store.NewReportRepo(db),
	}

	provider := mock.New()         // Use mock for now
	mailer := email.NewLogMailer() // Use dummy mailer

	services := service.NewServices(repos, provider, mailer, cfg)

	// Setup JWT service for admin authentication
	jwtSvc := auth.NewJWTService(cfg.Auth.JWTSecret, cfg.Auth.JWTAccessTTL, cfg.Auth.JWTRefreshTTL)

	// Bootstrap default admin if none exists
	if err := services.Admin.EnsureBootstrap(context.Background(), cfg.Auth.BootstrapEmail, cfg.Auth.BootstrapPass); err != nil {
		slog.Warn("admin bootstrap note", "msg", err.Error())
	}

	e := echo.New()
	e.HideBanner = true

	// Middlewares
	e.Use(middleware.Recover())
	e.Use(middleware.Logger())

	e.GET("/healthz", func(c echo.Context) error {
		return c.JSON(200, map[string]string{"status": "ok"})
	})

	// Setup Routes
	if err := handler.Register(e, services, cfg, jwtSvc); err != nil {
		slog.Error("failed to register routes", "err", err)
		os.Exit(1)
	}

	// Start server
	go func() {
		port := 7575
		if cfg.App.Port != "" {
			fmt.Sscanf(cfg.App.Port, "%d", &port)
		}
		addr := fmt.Sprintf(":%d", port)
		slog.Info("Starting server", "addr", addr)
		if err := e.Start(addr); err != nil {
			slog.Info("shutting down the server")
		}
	}()

	// Graceful shutdown
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, os.Interrupt, syscall.SIGTERM)
	<-quit

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := e.Shutdown(ctx); err != nil {
		e.Logger.Fatal(err)
	}
}
