package auth

import (
	"testing"
	"time"

	"store.hanzserver.online/internal/domain"
)

func TestHashAndVerifyPassword(t *testing.T) {
	hash, err := HashPassword("S3cretPass!")
	if err != nil {
		t.Fatalf("HashPassword error: %v", err)
	}
	if !VerifyPassword(hash, "S3cretPass!") {
		t.Error("VerifyPassword should accept the correct password")
	}
	if VerifyPassword(hash, "wrong") {
		t.Error("VerifyPassword should reject a wrong password")
	}
}

func TestJWT_RoundTrip(t *testing.T) {
	svc := NewJWTService("0123456789abcdef0123456789abcdef", 15*time.Minute, 7*24*time.Hour)
	admin := domain.Admin{ID: 42, Email: "admin@example.com", Name: "Admin", Role: domain.RoleSuperAdmin}

	access, err := svc.IssueAccess(admin)
	if err != nil {
		t.Fatalf("IssueAccess error: %v", err)
	}
	claims, err := svc.Verify(access)
	if err != nil {
		t.Fatalf("Verify error: %v", err)
	}
	if claims.AdminID != 42 || claims.Email != "admin@example.com" {
		t.Errorf("unexpected claims: %+v", claims)
	}
	if claims.TokenType != "access" {
		t.Errorf("TokenType = %q, want access", claims.TokenType)
	}
}

func TestJWT_RefreshRejectedAsAccess(t *testing.T) {
	svc := NewJWTService("0123456789abcdef0123456789abcdef", 15*time.Minute, 7*24*time.Hour)
	admin := domain.Admin{ID: 7, Email: "a@b.c", Name: "A", Role: domain.RoleStaff}

	refresh, err := svc.IssueRefresh(admin)
	if err != nil {
		t.Fatalf("IssueRefresh error: %v", err)
	}
	if _, err := svc.VerifyRefresh(refresh); err != nil {
		t.Errorf("VerifyRefresh should accept a refresh token: %v", err)
	}
	access, _ := svc.IssueAccess(admin)
	if _, err := svc.VerifyRefresh(access); err == nil {
		t.Error("VerifyRefresh must reject an access token")
	}
}

func TestJWT_ExpiredTokenRejected(t *testing.T) {
	svc := NewJWTService("0123456789abcdef0123456789abcdef", -1*time.Minute, 7*24*time.Hour)
	admin := domain.Admin{ID: 1, Email: "a@b.c", Name: "A", Role: domain.RoleAdmin}

	tok, _ := svc.IssueAccess(admin)
	if _, err := svc.Verify(tok); err == nil {
		t.Error("Verify must reject an expired token")
	}
}

func TestJWT_WrongSecretRejected(t *testing.T) {
	signer := NewJWTService("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 15*time.Minute, time.Hour)
	verifier := NewJWTService("bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 15*time.Minute, time.Hour)
	admin := domain.Admin{ID: 1, Email: "a@b.c", Name: "A", Role: domain.RoleAdmin}

	tok, _ := signer.IssueAccess(admin)
	if _, err := verifier.Verify(tok); err == nil {
		t.Error("Verify must reject a token signed with a different secret")
	}
}
