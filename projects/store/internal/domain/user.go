package domain

import (
	"errors"
	"strings"
	"time"
)

var (
	ErrAdminNotFound      = errors.New("admin user not found")
	ErrInvalidCredentials = errors.New("invalid email or password")
	ErrAdminInactive      = errors.New("admin account is inactive")
	ErrUnauthorized       = errors.New("unauthorized")
	ErrForbidden          = errors.New("forbidden: insufficient permissions")
)

type Role string

const (
	RoleSuperAdmin Role = "superadmin"
	RoleAdmin      Role = "admin"
	RoleStaff      Role = "staff"
)

// Admin represents an authenticated operator of the store.
type Admin struct {
	ID           int64      `json:"id"`
	Email        string     `json:"email"`
	PasswordHash string     `json:"-"`
	Name         string     `json:"name"`
	Role         Role       `json:"role"`
	IsActive     bool       `json:"is_active"`
	LastLoginAt  *time.Time `json:"last_login_at"`
	CreatedAt    time.Time  `json:"created_at"`
	UpdatedAt    time.Time  `json:"updated_at"`
}

// CanManageSettings reports whether this admin can edit system-level settings.
func (a Admin) CanManageSettings() bool {
	return a.Role == RoleSuperAdmin || a.Role == RoleAdmin
}

// CanManageStaff reports whether this admin can invite or delete other admins.
func (a Admin) CanManageStaff() bool {
	return a.Role == RoleSuperAdmin
}

// CleanEmail normalizes an email address.
func CleanEmail(email string) string {
	return strings.ToLower(strings.TrimSpace(email))
}
