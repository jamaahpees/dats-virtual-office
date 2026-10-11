package service

import (
	"context"
	"fmt"
	"strings"

	"store.hanzserver.online/internal/auth"
	"store.hanzserver.online/internal/domain"
	"store.hanzserver.online/internal/store"
)

// SettingsService exposes runtime store settings (key/value) and provides
// typed getters so callers don't sprinkle string literals across the codebase.
type SettingsService struct {
	repo *store.SettingsRepo
}

func NewSettingsService(repo *store.SettingsRepo) *SettingsService {
	return &SettingsService{repo: repo}
}

// Well-known setting keys. Adding one here is the only change needed to expose
// a new knob in the admin panel.
const (
	SettingStoreName      = "store_name"
	SettingStoreTagline   = "store_tagline"
	SettingContactEmail   = "contact_email"
	SettingBannerText     = "banner_text"
	SettingMaintenance    = "maintenance_mode"
	SettingFooterNote     = "footer_note"
	SettingWhatsApp       = "whatsapp_number"
	SettingInstagram      = "instagram_url"
)

// Defaults returned when a key has never been set.
var settingDefaults = map[string]string{
	SettingStoreName:    "Hanzstore",
	SettingStoreTagline: "Toko produk digital terbaik",
	SettingContactEmail: "support@hanzserver.online",
	SettingMaintenance:  "false",
	SettingFooterNote:   "© Hanzstore. Semua hak dilindungi.",
}

// All returns every setting merged over its default.
func (s *SettingsService) All(ctx context.Context) (map[string]string, error) {
	vals, err := s.repo.All(ctx)
	if err != nil {
		return nil, err
	}
	out := make(map[string]string, len(settingDefaults))
	for k, v := range settingDefaults {
		out[k] = v
	}
	for k, v := range vals {
		out[k] = v
	}
	return out, nil
}

func (s *SettingsService) Get(ctx context.Context, key string) string {
	return s.repo.Get(ctx, key, settingDefaults[key])
}

// IsMaintenance reports whether the storefront should show the holding page.
func (s *SettingsService) IsMaintenance(ctx context.Context) bool {
	return strings.EqualFold(s.Get(ctx, SettingMaintenance), "true")
}

// Save applies a batch of settings on behalf of an admin.
func (s *SettingsService) Save(ctx context.Context, values map[string]string, updatedBy *int64) error {
	// Whitelist keys to prevent arbitrary writes.
	for k := range values {
		if _, ok := settingDefaults[k]; !ok {
			return fmt.Errorf("setting tidak dikenal: %s", k)
		}
	}
	return s.repo.SetMany(ctx, values, updatedBy)
}

// AdminService handles operator accounts: login, listing, and provisioning.
type AdminService struct {
	repo *store.AdminRepo
}

func NewAdminService(repo *store.AdminRepo) *AdminService {
	return &AdminService{repo: repo}
}

func (s *AdminService) Repo() *store.AdminRepo {
	return s.repo
}

// Login verifies credentials and returns the admin plus fresh tokens.
func (s *AdminService) Login(ctx context.Context, jwt *auth.JWTService, email, password string) (domain.Admin, string, string, error) {
	admin, err := s.repo.GetByEmail(ctx, email)
	if err != nil {
		return domain.Admin{}, "", "", domain.ErrInvalidCredentials
	}
	if !admin.IsActive {
		return domain.Admin{}, "", "", domain.ErrAdminInactive
	}
	if !auth.VerifyPassword(admin.PasswordHash, password) {
		return domain.Admin{}, "", "", domain.ErrInvalidCredentials
	}

	access, err := jwt.IssueAccess(admin)
	if err != nil {
		return admin, "", "", err
	}
	refresh, err := jwt.IssueRefresh(admin)
	if err != nil {
		return admin, "", "", err
	}
	if err := s.repo.UpdateLastLogin(ctx, admin.ID); err != nil {
		// Non-fatal: login still succeeded.
		fmt.Printf("warn: update last login: %v\n", err)
	}
	return admin, access, refresh, nil
}

func (s *AdminService) List(ctx context.Context) ([]domain.Admin, error) {
	return s.repo.List(ctx)
}

// Create provisions a new operator. Only a superadmin may call this.
func (s *AdminService) Create(ctx context.Context, email, password, name string, role domain.Role) error {
	if strings.TrimSpace(email) == "" || strings.TrimSpace(password) == "" {
		return fmt.Errorf("email dan password wajib diisi")
	}
	if len(password) < 8 {
		return fmt.Errorf("password minimal 8 karakter")
	}
	hash, err := auth.HashPassword(password)
	if err != nil {
		return err
	}
	return s.repo.Create(ctx, email, hash, name, role)
}

func (s *AdminService) Delete(ctx context.Context, id int64) error {
	return s.repo.Delete(ctx, id)
}

// EnsureBootstrap creates the first superadmin when the admins table is empty,
// using ADMIN_EMAIL / ADMIN_PASSWORD from the environment. Safe to run on every
// startup: it is a no-op once any admin exists.
func (s *AdminService) EnsureBootstrap(ctx context.Context, email, password string) error {
	n, err := s.repo.Count(ctx)
	if err != nil {
		return err
	}
	if n > 0 {
		return nil
	}
	if strings.TrimSpace(password) == "" {
		return fmt.Errorf("tidak ada admin; set ADMIN_EMAIL dan ADMIN_PASSWORD di .env untuk bootstrap")
	}
	return s.Create(ctx, email, password, "Superadmin", domain.RoleSuperAdmin)
}
