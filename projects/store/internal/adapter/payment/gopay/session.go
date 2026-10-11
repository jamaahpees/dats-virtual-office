package gopay

import (
	"encoding/json"
	"sync"
	"time"
)

// SessionData mirrors the reference implementation's cached GoPay session:
// access/refresh tokens, cookie, merchant id and outlet name.
type SessionData struct {
	AccessToken  string    `json:"access_token"`
	RefreshToken string    `json:"refresh_token"`
	Cookie       string    `json:"cookie"`
	MerchantID   string    `json:"merchant_id"`
	PhoneNumber  string    `json:"phone_number"`
	OutletName   string    `json:"outlet_name"`
	ObtainedAt   time.Time `json:"obtained_at"`
	ExpiresAt    time.Time `json:"expires_at"`
}

// SessionManager holds the GoPay merchant session in memory plus a DB-backed
// copy so it survives restarts.
type SessionManager struct {
	mu     sync.RWMutex
	data   SessionData
	source SessionSource
}

// SessionSource abstracts where the persisted session is read from / written to.
type SessionSource interface {
	Load() (SessionData, error)
	Save(SessionData) error
}

func NewSessionManager() *SessionManager {
	return &SessionManager{data: SessionData{}}
}

// SetSource installs the persistent backing store and loads any saved session.
func (sm *SessionManager) SetSource(src SessionSource) error {
	sm.mu.Lock()
	defer sm.mu.Unlock()
	sm.source = src
	if src == nil {
		return nil
	}
	d, err := src.Load()
	if err != nil {
		return err
	}
	sm.data = d
	return nil
}

func (sm *SessionManager) Get() SessionData {
	sm.mu.RLock()
	defer sm.mu.RUnlock()
	return sm.data
}

func (sm *SessionManager) Set(d SessionData) error {
	sm.mu.Lock()
	sm.data = d
	sm.mu.Unlock()
	if sm.source != nil {
		return sm.source.Save(d)
	}
	return nil
}

// IsValid reports whether the session is present and not yet expired.
func (sm *SessionManager) IsValid() bool {
	sm.mu.RLock()
	defer sm.mu.RUnlock()
	if sm.data.AccessToken == "" {
		return false
	}
	return time.Now().Before(sm.data.ExpiresAt)
}

// ValidHeaders returns the headers required by the GoPay merchant API.
func (sm *SessionManager) ValidHeaders() map[string]string {
	sm.mu.RLock()
	defer sm.mu.RUnlock()
	return map[string]string{
		"Authorization": "Bearer " + sm.data.AccessToken,
		"Cookie":        sm.data.Cookie,
		"Content-Type":  "application/json",
	}
}

// --- DB-backed source -------------------------------------------------------

// DBSessionSource persists the session as JSON in the payment_sessions table.
type DBSessionSource struct {
	provider string
	persist  func(provider, jsonBlob string) error
	load     func(provider string) (string, error)
}

func NewDBSessionSource(persist func(provider, blob string) error, load func(provider string) (string, error)) *DBSessionSource {
	return &DBSessionSource{provider: "gopay", persist: persist, load: load}
}

func (s *DBSessionSource) Save(d SessionData) error {
	blob, err := json.Marshal(d)
	if err != nil {
		return err
	}
	return s.persist(s.provider, string(blob))
}

func (s *DBSessionSource) Load() (SessionData, error) {
	var out SessionData
	if s.load == nil {
		return out, nil
	}
	blob, err := s.load(s.provider)
	if err != nil || blob == "" {
		return out, err
	}
	err = json.Unmarshal([]byte(blob), &out)
	return out, err
}

var _ = time.Now
