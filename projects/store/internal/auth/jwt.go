// Package auth implements admin authentication: bcrypt password hashing and
// JWT access/refresh token issuance and verification.
package auth

import (
	"errors"
	"fmt"
	"time"

	"github.com/golang-jwt/jwt/v5"
	"golang.org/x/crypto/bcrypt"

	"store.hanzserver.online/internal/domain"
)

var (
	ErrInvalidToken = errors.New("invalid or expired token")
	ErrWrongSubject = errors.New("token subject mismatch")
)

// HashPassword bcrypts a plaintext password (cost 12 — ~250ms, fine for an
// admin login that happens a few times a day).
func HashPassword(plain string) (string, error) {
	hash, err := bcrypt.GenerateFromPassword([]byte(plain), 12)
	if err != nil {
		return "", fmt.Errorf("hash password: %w", err)
	}
	return string(hash), nil
}

// VerifyPassword reports whether plain matches the stored bcrypt hash.
func VerifyPassword(hash, plain string) bool {
	return bcrypt.CompareHashAndPassword([]byte(hash), []byte(plain)) == nil
}

// Claims is the JWT body we issue to logged-in admins.
type Claims struct {
	AdminID int64           `json:"admin_id"`
	Email   string          `json:"email"`
	Name    string          `json:"name"`
	Role    domain.Role     `json:"role"`
	TokenType string        `json:"token_type"` // "access" | "refresh"
	jwt.RegisteredClaims
}

// JWTService signs and verifies admin tokens.
type JWTService struct {
	secret      []byte
	accessTTL   time.Duration
	refreshTTL  time.Duration
}

func NewJWTService(secret string, accessTTL, refreshTTL time.Duration) *JWTService {
	return &JWTService{secret: []byte(secret), accessTTL: accessTTL, refreshTTL: refreshTTL}
}

// IssueAccess returns a short-lived token for API calls.
func (s *JWTService) IssueAccess(a domain.Admin) (string, error) {
	now := time.Now()
	claims := Claims{
		AdminID:   a.ID,
		Email:     a.Email,
		Name:      a.Name,
		Role:      a.Role,
		TokenType: "access",
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   fmt.Sprintf("%d", a.ID),
			IssuedAt:  jwt.NewNumericDate(now),
			NotBefore: jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(s.accessTTL)),
		},
	}
	return s.sign(claims)
}

// IssueRefresh returns a long-lived token used only to obtain new access tokens.
func (s *JWTService) IssueRefresh(a domain.Admin) (string, error) {
	now := time.Now()
	claims := Claims{
		AdminID:   a.ID,
		Email:     a.Email,
		Name:      a.Name,
		Role:      a.Role,
		TokenType: "refresh",
		RegisteredClaims: jwt.RegisteredClaims{
			Subject:   fmt.Sprintf("%d", a.ID),
			IssuedAt:  jwt.NewNumericDate(now),
			NotBefore: jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(now.Add(s.refreshTTL)),
		},
	}
	return s.sign(claims)
}

func (s *JWTService) sign(claims Claims) (string, error) {
	tok := jwt.NewWithClaims(jwt.SigningMethodHS256, claims)
	signed, err := tok.SignedString(s.secret)
	if err != nil {
		return "", fmt.Errorf("sign token: %w", err)
	}
	return signed, nil
}

// Verify parses a token and returns its claims, rejecting expired or
// malformed tokens and wrong signing methods.
func (s *JWTService) Verify(tokenStr string) (Claims, error) {
	var claims Claims
	token, err := jwt.ParseWithClaims(tokenStr, &claims, func(t *jwt.Token) (any, error) {
		if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {
			return nil, fmt.Errorf("unexpected signing method: %v", t.Header["alg"])
		}
		return s.secret, nil
	})
	if err != nil {
		return Claims{}, fmt.Errorf("%w: %s", ErrInvalidToken, err)
	}
	if !token.Valid {
		return Claims{}, ErrInvalidToken
	}
	return claims, nil
}

// VerifyRefresh verifies a token that must be a refresh token.
func (s *JWTService) VerifyRefresh(tokenStr string) (Claims, error) {
	claims, err := s.Verify(tokenStr)
	if err != nil {
		return Claims{}, err
	}
	if claims.TokenType != "refresh" {
		return Claims{}, fmt.Errorf("%w: expected refresh token", ErrInvalidToken)
	}
	return claims, nil
}
