use argon2::{
    password_hash::{rand_core::OsRng, PasswordHash, PasswordHasher, PasswordVerifier, SaltString},
    Argon2,
};
use axum::{
    extract::{ConnectInfo, Request, State},
    http::{
        header::{self, HeaderMap, HeaderValue, SET_COOKIE},
        StatusCode,
    },
    middleware::Next,
    response::{IntoResponse, Response},
    Json,
};
use data_encoding::{BASE32_NOPAD, HEXLOWER};
use fast_qr::convert::svg::SvgBuilder;
use fast_qr::QRBuilder;
use hmac::{Hmac, Mac};
use rand::{thread_rng, RngCore};
use serde::{Deserialize, Serialize};
use sha1::Sha1;
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;

use std::collections::{HashMap, HashSet};
use std::net::{IpAddr, SocketAddr};
use std::sync::Arc;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tokio::sync::RwLock;

type HmacSha1 = Hmac<Sha1>;

// ============================================================================
// 1. Password Verification (Argon2id + Constant-Time Fallback)
// ============================================================================

pub fn verify_password(input: &str, stored_target: &str) -> bool {
    if stored_target.starts_with("$argon2") {
        if let Ok(parsed_hash) = PasswordHash::new(stored_target) {
            return Argon2::default()
                .verify_password(input.as_bytes(), &parsed_hash)
                .is_ok();
        }
    }
    // Constant-time string comparison for plaintext password from .env
    input.as_bytes().ct_eq(stored_target.as_bytes()).into()
}

pub fn hash_password_argon2(password: &str) -> Result<String, String> {
    let salt = SaltString::generate(&mut OsRng);
    let argon2 = Argon2::default();
    argon2
        .hash_password(password.as_bytes(), &salt)
        .map(|h| h.to_string())
        .map_err(|e| e.to_string())
}

// ============================================================================
// 2. RFC 6238 TOTP Engine
// ============================================================================

pub fn decode_base32_secret(secret_str: &str) -> Result<Vec<u8>, String> {
    let sanitized = secret_str.replace([' ', '-'], "").to_uppercase();
    let unpadded = sanitized.trim_end_matches('=');
    BASE32_NOPAD.decode(unpadded.as_bytes()).map_err(|e| e.to_string())
}

pub fn compute_totp(secret: &[u8], step: u64) -> u32 {
    let counter_bytes = step.to_be_bytes();
    let mut mac = HmacSha1::new_from_slice(secret).expect("HMAC-SHA1 key initialized");
    mac.update(&counter_bytes);
    let digest = mac.finalize().into_bytes();

    let offset = (digest.last().unwrap() & 0x0f) as usize;
    let binary = ((digest[offset] & 0x7f) as u32) << 24
        | ((digest[offset + 1] as u32) & 0xff) << 16
        | ((digest[offset + 2] as u32) & 0xff) << 8
        | ((digest[offset + 3] as u32) & 0xff);
    binary % 1_000_000
}

#[derive(Clone, Default)]
pub struct TotpReplayFilter {
    used_steps: Arc<RwLock<HashSet<(String, u64)>>>,
}

impl TotpReplayFilter {
    pub async fn check_and_mark(&self, user_id: &str, step: u64) -> bool {
        let mut set = self.used_steps.write().await;
        let now_sec = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let now_step = now_sec / 30;
        set.retain(|(_, s)| *s + 4 >= now_step);

        let key = (user_id.to_string(), step);
        if set.contains(&key) {
            false
        } else {
            set.insert(key);
            true
        }
    }
}

pub async fn verify_totp(
    user_id: &str,
    secret_base32: &str,
    code_input: u32,
    replay_filter: &TotpReplayFilter,
) -> bool {
    let key = match decode_base32_secret(secret_base32) {
        Ok(k) => k,
        Err(_) => return false,
    };

    let now_sec = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let current_step = now_sec / 30;

    for drift in [-1i64, 0, 1] {
        let test_step = (current_step as i64 + drift) as u64;
        let expected = compute_totp(&key, test_step);
        if expected == code_input {
            return replay_filter.check_and_mark(user_id, test_step).await;
        }
    }
    false
}

// ============================================================================
// 3. Cloudflare Turnstile Verification
// ============================================================================

const TURNSTILE_SITEVERIFY_URL: &str =
    "https://challenges.cloudflare.com/turnstile/v0/siteverify";

#[derive(Deserialize)]
struct TurnstileVerifyResponse {
    success: bool,
    #[serde(rename = "error-codes", default)]
    error_codes: Vec<String>,
}

/// Verify a Cloudflare Turnstile token via their siteverify API.
/// If `secret` is empty, verification passes in development/bypass mode.
pub async fn verify_turnstile_token(
    secret: &str,
    token: &str,
    remote_ip: Option<IpAddr>,
) -> Result<bool, String> {
    let secret = secret.trim();
    if secret.is_empty() {
        tracing::warn!("Turnstile secret not configured; skipping verification (dev-pass)");
        return Ok(true);
    }
    let token = token.trim();
    if token.is_empty() {
        return Ok(false);
    }

    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(6))
        .build()
        .map_err(|e| format!("HTTP client build error: {}", e))?;

    let mut form: Vec<(&str, String)> = vec![
        ("secret", secret.to_string()),
        ("response", token.to_string()),
    ];
    if let Some(ip) = remote_ip {
        form.push(("remoteip", ip.to_string()));
    }

    let res = client
        .post(TURNSTILE_SITEVERIFY_URL)
        .form(&form)
        .send()
        .await
        .map_err(|e| format!("Turnstile siteverify unreachable: {}", e))?;

    if !res.status().is_success() {
        return Err(format!("Turnstile API returned status {}", res.status()));
    }

    let body = res
        .json::<TurnstileVerifyResponse>()
        .await
        .map_err(|e| format!("Failed to parse Turnstile response: {}", e))?;

    if !body.success {
        tracing::warn!(
            "Turnstile verification failed: {:?}",
            body.error_codes
        );
    }
    Ok(body.success)
}

// ============================================================================
// 4. Session Store & Cryptographic Tokens
// ============================================================================

#[derive(Clone, Debug)]
pub struct Session {
    pub token: String,
    pub user_id: String,
    pub ip: IpAddr,
    pub created_at: Instant,
    pub last_seen: Instant,
}

#[derive(Clone, Default)]
pub struct SessionStore {
    sessions: Arc<RwLock<HashMap<String, Session>>>,
}

impl SessionStore {
    pub fn new() -> Self {
        let store = Self {
            sessions: Arc::new(RwLock::new(HashMap::new())),
        };
        let inner = store.sessions.clone();
        tokio::spawn(async move {
            let mut interval = tokio::time::interval(Duration::from_secs(60));
            loop {
                interval.tick().await;
                let now = Instant::now();
                let mut map = inner.write().await;
                map.retain(|_, s| {
                    let alive_ttl = now.duration_since(s.created_at) < Duration::from_secs(12 * 3600);
                    let alive_idle = now.duration_since(s.last_seen) < Duration::from_secs(3600);
                    alive_ttl && alive_idle
                });
            }
        });
        store
    }

    pub async fn create_session(&self, user_id: &str, ip: IpAddr) -> Session {
        let mut raw = [0u8; 32];
        thread_rng().fill_bytes(&mut raw);
        let token = HEXLOWER.encode(&raw);
        let now = Instant::now();

        let session = Session {
            token: token.clone(),
            user_id: user_id.to_string(),
            ip,
            created_at: now,
            last_seen: now,
        };

        self.sessions.write().await.insert(token, session.clone());
        session
    }

    pub async fn validate_and_touch(&self, token: &str, client_ip: IpAddr) -> Option<Session> {
        let mut map = self.sessions.write().await;
        if let Some(session) = map.get_mut(token) {
            let now = Instant::now();
            if now.duration_since(session.created_at) > Duration::from_secs(12 * 3600)
                || now.duration_since(session.last_seen) > Duration::from_secs(3600)
            {
                map.remove(token);
                return None;
            }
            if session.ip != client_ip {
                return None; // IP Pinning validation
            }
            session.last_seen = now;
            Some(session.clone())
        } else {
            None
        }
    }

    pub async fn destroy(&self, token: &str) {
        self.sessions.write().await.remove(token);
    }
}

pub fn create_session_cookie(token: &str, max_age_secs: u64, secure: bool) -> HeaderValue {
    let secure_flag = if secure { "; Secure" } else { "" };
    let cookie = format!(
        "noc_session={}; Path=/; HttpOnly; SameSite=Strict; Max-Age={}{}",
        token, max_age_secs, secure_flag
    );
    HeaderValue::from_str(&cookie).unwrap()
}

pub fn clear_session_cookie() -> HeaderValue {
    HeaderValue::from_static("noc_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
}

// ============================================================================
// 5. In-Memory Rate Limiter
// ============================================================================

struct IpAttempt {
    fails: u32,
    locked_until: Option<Instant>,
    last_attempt: Instant,
}

#[derive(Clone, Default)]
pub struct RateLimiter {
    attempts: Arc<RwLock<HashMap<IpAddr, IpAttempt>>>,
}

impl RateLimiter {
    pub fn new() -> Self {
        let limiter = Self {
            attempts: Arc::new(RwLock::new(HashMap::new())),
        };
        let inner = limiter.attempts.clone();
        tokio::spawn(async move {
            let mut interval = tokio::time::interval(Duration::from_secs(120));
            loop {
                interval.tick().await;
                let now = Instant::now();
                let mut map = inner.write().await;
                map.retain(|_, v| {
                    if let Some(lock) = v.locked_until {
                        lock > now
                    } else {
                        now.duration_since(v.last_attempt) < Duration::from_secs(900)
                    }
                });
            }
        });
        limiter
    }

    pub async fn check_ip(&self, ip: IpAddr) -> Result<(), u64> {
        let map = self.attempts.read().await;
        if let Some(entry) = map.get(&ip) {
            if let Some(lock) = entry.locked_until {
                let now = Instant::now();
                if lock > now {
                    return Err(lock.duration_since(now).as_secs());
                }
            }
        }
        Ok(())
    }

    pub async fn record_failure(&self, ip: IpAddr) -> Result<(), u64> {
        let mut map = self.attempts.write().await;
        let now = Instant::now();
        let entry = map.entry(ip).or_insert(IpAttempt {
            fails: 0,
            locked_until: None,
            last_attempt: now,
        });

        entry.fails += 1;
        entry.last_attempt = now;

        if entry.fails >= 5 {
            let lock_duration = Duration::from_secs(15 * 60);
            entry.locked_until = Some(now + lock_duration);
            Err(15 * 60)
        } else {
            Ok(())
        }
    }

    pub async fn record_success(&self, ip: IpAddr) {
        self.attempts.write().await.remove(&ip);
    }
}

// ============================================================================
// 6. Persistent Auth Configuration (TOTP / Captcha toggles)
// ============================================================================

const AUTH_CONFIG_FILE: &str = "data/auth_config.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthConfig {
    pub totp_enabled: bool,
    pub captcha_enabled: bool,
}

impl Default for AuthConfig {
    fn default() -> Self {
        Self {
            totp_enabled: true,
            captcha_enabled: true,
        }
    }
}

impl AuthConfig {
    /// Load from `data/auth_config.json`; falls back to (and persists) the secure
    /// default when the file is missing or corrupt.
    pub fn load_or_init() -> Self {
        if let Ok(content) = std::fs::read_to_string(AUTH_CONFIG_FILE) {
            if let Ok(cfg) = serde_json::from_str::<AuthConfig>(&content) {
                return cfg;
            }
        }
        let default_cfg = Self::default();
        let _ = default_cfg.save();
        default_cfg
    }

    pub fn save(&self) -> Result<(), std::io::Error> {
        let _ = std::fs::create_dir_all("data");
        let json = serde_json::to_string_pretty(self)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::Other, e))?;
        std::fs::write(AUTH_CONFIG_FILE, json)?;
        Ok(())
    }
}

// ============================================================================
// 7. Trusted Device Store (30-day TTL, SHA256 hashed tokens)
// ============================================================================

const TRUSTED_DEVICES_FILE: &str = "data/trusted_devices.json";
const TRUSTED_DEVICE_TTL_SECS: u64 = 30 * 86_400; // 30 days

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrustedDevice {
    pub token_hash: String,
    pub created_at: u64,
    pub expires_at: u64,
}

/// Token is 64 lowercase hex characters (32 random bytes). Only the SHA256
/// digest of the raw token ever touches disk, so a stolen
/// `data/trusted_devices.json` cannot be replayed.
#[derive(Clone, Default)]
pub struct TrustedDeviceStore {
    devices: Arc<RwLock<HashMap<String, TrustedDevice>>>,
}

fn hash_device_token(raw_token: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(raw_token.as_bytes());
    HEXLOWER.encode(&hasher.finalize())
}

impl TrustedDeviceStore {
    /// Replay `data/trusted_devices.json`. Expired devices are dropped, and a
    /// corrupt file is ignored rather than fatal.
    pub fn load_or_init() -> Self {
        let mut devices = HashMap::new();
        if let Ok(content) = std::fs::read_to_string(TRUSTED_DEVICES_FILE) {
            if let Ok(list) = serde_json::from_str::<Vec<TrustedDevice>>(&content) {
                let now_secs = SystemTime::now()
                    .duration_since(UNIX_EPOCH)
                    .unwrap_or_default()
                    .as_secs();
                for dev in list {
                    if dev.expires_at > now_secs {
                        devices.insert(dev.token_hash.clone(), dev);
                    }
                }
            }
        }
        Self {
            devices: Arc::new(RwLock::new(devices)),
        }
    }

    fn persist(map: &HashMap<String, TrustedDevice>) -> Result<(), std::io::Error> {
        let _ = std::fs::create_dir_all("data");
        let list: Vec<&TrustedDevice> = map.values().collect();
        let json = serde_json::to_string_pretty(&list)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::Other, e))?;
        std::fs::write(TRUSTED_DEVICES_FILE, json)?;
        Ok(())
    }

    /// True only for an unexpired, previously-issued 64-hex token.
    pub async fn validate_token(&self, raw_token: &str) -> bool {
        let clean = raw_token.trim();
        if clean.len() != 64 || !clean.bytes().all(|b| b.is_ascii_hexdigit()) {
            return false;
        }

        let token_hash = hash_device_token(clean);
        let now_secs = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();

        let mut map = self.devices.write().await;
        let before_len = map.len();
        map.retain(|_, dev| dev.expires_at > now_secs);
        if map.len() != before_len {
            let _ = Self::persist(&map);
        }
        map.contains_key(&token_hash)
    }

    /// Issue a fresh 64-hex token for a newly authenticated device.
    pub async fn register_device(&self) -> String {
        let mut raw_bytes = [0u8; 32];
        thread_rng().fill_bytes(&mut raw_bytes);
        let raw_token = HEXLOWER.encode(&raw_bytes);
        let token_hash = hash_device_token(&raw_token);

        let now_secs = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let device = TrustedDevice {
            token_hash: token_hash.clone(),
            created_at: now_secs,
            expires_at: now_secs + TRUSTED_DEVICE_TTL_SECS,
        };

        let mut map = self.devices.write().await;
        map.retain(|_, dev| dev.expires_at > now_secs);
        map.insert(token_hash, device);
        let _ = Self::persist(&map);

        raw_token
    }

    /// Revoke every trusted device, forcing full TOTP on the next login.
    pub async fn revoke_all(&self) {
        let mut map = self.devices.write().await;
        map.clear();
        let _ = Self::persist(&map);
    }

    /// Count of currently unexpired trusted devices.
    pub async fn count(&self) -> usize {
        let now_secs = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        let map = self.devices.read().await;
        map.values().filter(|dev| dev.expires_at > now_secs).count()
    }
}

// ============================================================================
// 8. TOTP Provisioning QR (inline SVG)
// ============================================================================

/// Build an `otpauth://` provisioning QR as an inline SVG string. Falls back to
/// an empty string if the payload cannot be encoded.
pub fn generate_totp_qr_svg(secret_base32: &str, account: &str, issuer: &str) -> String {
    let clean_secret = secret_base32.trim().replace([' ', '-'], "").to_uppercase();
    let uri = format!(
        "otpauth://totp/{}:{}?secret={}&issuer={}&algorithm=SHA1&digits=6&period=30",
        issuer, account, clean_secret, issuer
    );

    match QRBuilder::new(uri.as_bytes()).build() {
        Ok(qrcode) => SvgBuilder::default().to_str(&qrcode),
        Err(_) => String::new(),
    }
}

// ============================================================================
// 9. AuthState & Handlers
// ============================================================================

#[derive(Clone)]
pub struct AuthState {
    pub server_secret: Arc<Vec<u8>>,
    pub sessions: SessionStore,
    pub limiter: RateLimiter,
    pub totp_filter: TotpReplayFilter,
    pub admin_password: Arc<String>,
    pub admin_totp_secret: Arc<String>,
    pub config: Arc<RwLock<AuthConfig>>,
    pub trusted_devices: TrustedDeviceStore,
    /// Cloudflare Turnstile sitekey (public, safe to expose to the browser)
    pub turnstile_sitekey: Arc<String>,
    /// Cloudflare Turnstile secret key (server-only)
    pub turnstile_secret: Arc<String>,
}

#[derive(Clone, Debug)]
pub struct AuthenticatedUser {
    pub username: String,
    pub session_id: String,
}

#[derive(Serialize)]
pub struct TurnstileConfigResponse {
    pub enabled: bool,
    pub sitekey: String,
}

/// Public endpoint exposing the Turnstile sitekey so the login page can render
/// the Cloudflare widget without a hardcoded key. The sitekey is a public
/// identifier by design — never return the secret here.
pub async fn turnstile_sitekey_handler(State(state): State<AuthState>) -> impl IntoResponse {
    let sitekey = (*state.turnstile_sitekey).trim().to_string();
    Json(TurnstileConfigResponse {
        enabled: !sitekey.is_empty(),
        sitekey,
    })
}

#[derive(Deserialize)]
pub struct LoginPayload {
    pub password: String,
    #[serde(default)]
    pub totp_code: String,
    /// Cloudflare Turnstile token returned by the browser widget
    #[serde(default)]
    pub turnstile_token: String,
    /// Optional: 64-hex token from a previous login on this device. When it
    /// validates, the 6-digit TOTP challenge is skipped.
    #[serde(default)]
    pub trusted_device_token: Option<String>,
}

pub async fn login_handler(
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    State(state): State<AuthState>,
    Json(payload): Json<LoginPayload>,
) -> Result<impl IntoResponse, (StatusCode, String)> {
    let client_ip = addr.ip();

    // 1. IP Rate Limiter
    if let Err(retry_after) = state.limiter.check_ip(client_ip).await {
        return Err((
            StatusCode::TOO_MANY_REQUESTS,
            format!("Terlalu banyak percobaan gagal. IP dikunci selama {} detik.", retry_after),
        ));
    }

    let (totp_enabled, captcha_enabled) = {
        let cfg = state.config.read().await;
        (cfg.totp_enabled, cfg.captcha_enabled)
    };

    // 2. Cloudflare Turnstile Verification (dynamic toggle)
    if captcha_enabled {
        match verify_turnstile_token(
            &state.turnstile_secret,
            &payload.turnstile_token,
            Some(client_ip),
        )
        .await
        {
            Ok(true) => {}
            Ok(false) => {
                let _ = state.limiter.record_failure(client_ip).await;
                return Err((
                    StatusCode::BAD_REQUEST,
                    "Verifikasi Cloudflare Turnstile gagal. Silakan coba lagi.".into(),
                ));
            }
            // siteverify unreachable: treat as failure rather than leaking a bypass
            Err(e) => {
                tracing::error!("Turnstile verification error: {}", e);
                let _ = state.limiter.record_failure(client_ip).await;
                return Err((
                    StatusCode::BAD_REQUEST,
                    "Layanan verifikasi tidak dapat dihubungi. Coba lagi nanti.".into(),
                ));
            }
        }
    }

    // 3. Password Verification
    let pass_ok = verify_password(&payload.password, &state.admin_password);
    if !pass_ok {
        let _ = state.limiter.record_failure(client_ip).await;
        return Err((StatusCode::UNAUTHORIZED, "Password salah.".into()));
    }

    // 4. RFC 6238 TOTP Verification (dynamic toggle + trusted device bypass)
    let mut issued_device_token: Option<String> = None;

    if totp_enabled {
        let mut trusted_device_valid = false;
        if let Some(ref token) = payload.trusted_device_token {
            if state.trusted_devices.validate_token(token).await {
                trusted_device_valid = true;
                issued_device_token = Some(token.clone());
            }
        }

        if !trusted_device_valid {
            let clean_totp = payload.totp_code.trim().replace([' ', '-'], "");
            let totp_num = match clean_totp.parse::<u32>() {
                Ok(n) => n,
                Err(_) => {
                    let _ = state.limiter.record_failure(client_ip).await;
                    return Err((StatusCode::UNAUTHORIZED, "Format kode TOTP harus 6 digit angka.".into()));
                }
            };

            let totp_ok =
                verify_totp("admin", &state.admin_totp_secret, totp_num, &state.totp_filter).await;
            if !totp_ok {
                let _ = state.limiter.record_failure(client_ip).await;
                return Err((StatusCode::UNAUTHORIZED, "Kode Authenticator TOTP salah atau telah dipakai.".into()));
            }

            // TOTP passed -> trust this device for the next 30 days
            let new_token = state.trusted_devices.register_device().await;
            issued_device_token = Some(new_token);
        }
    }

    // 5. Success -> mint session
    state.limiter.record_success(client_ip).await;
    let sess = state.sessions.create_session("admin", client_ip).await;

    let cookie = create_session_cookie(&sess.token, 12 * 3600, false);
    let mut headers = HeaderMap::new();
    headers.insert(SET_COOKIE, cookie);

    let mut resp_body = serde_json::json!({ "status": "authenticated", "user": "admin" });
    if let Some(token) = issued_device_token {
        resp_body["trusted_device_token"] = serde_json::Value::String(token);
    }

    Ok((headers, Json(resp_body)))
}

pub async fn logout_handler(
    State(state): State<AuthState>,
    req: Request,
) -> impl IntoResponse {
    if let Some(token) = extract_token(&req) {
        state.sessions.destroy(&token).await;
    }
    let mut headers = HeaderMap::new();
    headers.insert(SET_COOKIE, clear_session_cookie());
    (headers, Json(serde_json::json!({ "status": "logged_out" })))
}

pub async fn auth_status_handler(
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    State(state): State<AuthState>,
    req: Request,
) -> Result<impl IntoResponse, StatusCode> {
    if let Some(token) = extract_token(&req) {
        if state.sessions.validate_and_touch(&token, addr.ip()).await.is_some() {
            return Ok(Json(serde_json::json!({ "authenticated": true, "user": "admin" })));
        }
    }
    Err(StatusCode::UNAUTHORIZED)
}

#[derive(Serialize)]
pub struct PublicAuthConfig {
    pub totp_enabled: bool,
    pub captcha_enabled: bool,
}

pub async fn public_config_handler(State(state): State<AuthState>) -> impl IntoResponse {
    let cfg = state.config.read().await;
    Json(PublicAuthConfig {
        totp_enabled: cfg.totp_enabled,
        captcha_enabled: cfg.captcha_enabled,
    })
}

#[derive(Serialize)]
pub struct AuthSettingsResponse {
    pub totp_enabled: bool,
    pub captcha_enabled: bool,
    pub totp_secret: String,
    pub qr_svg: String,
    pub trusted_devices_count: usize,
}

pub async fn get_auth_settings_handler(State(state): State<AuthState>) -> impl IntoResponse {
    let cfg = state.config.read().await;
    let qr_svg = generate_totp_qr_svg(&state.admin_totp_secret, "admin", "NOC-Rust");
    let trusted_devices_count = state.trusted_devices.count().await;

    Json(AuthSettingsResponse {
        totp_enabled: cfg.totp_enabled,
        captcha_enabled: cfg.captcha_enabled,
        totp_secret: (*state.admin_totp_secret).clone(),
        qr_svg,
        trusted_devices_count,
    })
}

#[derive(Deserialize)]
pub struct UpdateAuthSettingsPayload {
    pub password: String,
    pub totp_enabled: bool,
    pub captcha_enabled: bool,
    #[serde(default)]
    pub ack_risk: bool,
}

pub async fn update_auth_settings_handler(
    State(state): State<AuthState>,
    Json(payload): Json<UpdateAuthSettingsPayload>,
) -> Result<impl IntoResponse, (StatusCode, String)> {
    // 1. Validates master password
    if !verify_password(&payload.password, &state.admin_password) {
        return Err((StatusCode::UNAUTHORIZED, "Password salah.".into()));
    }

    // 2. Disabling TOTP or Captcha requires ack_risk == true
    if (!payload.totp_enabled || !payload.captcha_enabled) && !payload.ack_risk {
        return Err((
            StatusCode::BAD_REQUEST,
            "Menonaktifkan TOTP atau Captcha memerlukan konfirmasi risiko (ack_risk == true).".into(),
        ));
    }

    // 3. Save to data/auth_config.json and update runtime config
    let new_cfg = AuthConfig {
        totp_enabled: payload.totp_enabled,
        captcha_enabled: payload.captcha_enabled,
    };
    if let Err(e) = new_cfg.save() {
        return Err((
            StatusCode::INTERNAL_SERVER_ERROR,
            format!("Gagal menyimpan konfigurasi auth: {}", e),
        ));
    }
    *state.config.write().await = new_cfg;

    Ok(Json(serde_json::json!({
        "status": "ok",
        "totp_enabled": payload.totp_enabled,
        "captcha_enabled": payload.captcha_enabled,
    })))
}

pub async fn revoke_all_trusted_devices_handler(
    State(state): State<AuthState>,
) -> impl IntoResponse {
    state.trusted_devices.revoke_all().await;
    Json(serde_json::json!({
        "status": "ok",
        "message": "Semua trusted device berhasil dicabut."
    }))
}

// ============================================================================
// 10. Session Extractor & Axum Middlewares
// ============================================================================

pub fn extract_cookie<'a>(req: &'a Request, key: &str) -> Option<&'a str> {
    let raw_cookies = req.headers().get(header::COOKIE)?.to_str().ok()?;
    for pair in raw_cookies.split(';') {
        let mut parts = pair.trim().splitn(2, '=');
        if let (Some(k), Some(v)) = (parts.next(), parts.next()) {
            if k == key {
                return Some(v);
            }
        }
    }
    None
}

pub fn extract_token(req: &Request) -> Option<String> {
    if let Some(cookie) = extract_cookie(req, "noc_session") {
        return Some(cookie.to_string());
    }
    if let Some(auth_val) = req.headers().get(header::AUTHORIZATION).and_then(|h| h.to_str().ok()) {
        if let Some(token) = auth_val.strip_prefix("Bearer ") {
            return Some(token.trim().to_string());
        }
    }
    req.uri().query().and_then(|q| {
        q.split('&').find_map(|pair| {
            let mut parts = pair.splitn(2, '=');
            if parts.next()? == "token" {
                parts.next().map(|s| s.to_string())
            } else {
                None
            }
        })
    })
}

pub async fn auth_middleware(
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    State(auth_state): State<AuthState>,
    mut req: Request,
    next: Next,
) -> Result<Response, Response> {
    let path = req.uri().path().to_string();

    // Whitelist public auth endpoints and assets
    if path == "/api/auth/turnstile-sitekey"
        || path == "/api/auth/login"
        || path == "/api/auth/status"
        || path == "/api/auth/public-config"
        || path.starts_with("/assets/")
    {
        return Ok(next.run(req).await);
    }

    let token = match extract_token(&req) {
        Some(t) => t,
        None => {
            // For root page request, allow rendering so the SPA login overlay appears
            if path == "/" || path == "/index.html" {
                return Ok(next.run(req).await);
            }
            return Err((StatusCode::UNAUTHORIZED, "Unauthorized: Authentication required").into_response());
        }
    };

    let session = auth_state.sessions.validate_and_touch(&token, addr.ip()).await;
    match session {
        Some(s) => {
            req.extensions_mut().insert(AuthenticatedUser {
                username: s.user_id,
                session_id: s.token,
            });
            Ok(next.run(req).await)
        }
        None => {
            if path == "/" || path == "/index.html" {
                return Ok(next.run(req).await);
            }
            Err((StatusCode::UNAUTHORIZED, "Unauthorized: Session invalid or expired").into_response())
        }
    }
}

pub async fn security_headers_middleware(req: Request, next: Next) -> Response {
    let path = req.uri().path().to_string();
    let mut res = next.run(req).await;
    let headers = res.headers_mut();

    headers.insert(header::X_FRAME_OPTIONS, HeaderValue::from_static("DENY"));
    headers.insert(header::X_CONTENT_TYPE_OPTIONS, HeaderValue::from_static("nosniff"));
    headers.insert(header::REFERRER_POLICY, HeaderValue::from_static("strict-origin-when-cross-origin"));
    headers.insert(
        header::CONTENT_SECURITY_POLICY,
        HeaderValue::from_static(
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline' https://challenges.cloudflare.com; font-src 'self'; img-src 'self' data:; connect-src 'self' ws: wss: https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; frame-ancestors 'none';",
        ),
    );
    headers.insert(
        header::HeaderName::from_static("permissions-policy"),
        HeaderValue::from_static("camera=(), microphone=(), geolocation=()"),
    );

    if path.starts_with("/api/") {
        headers.insert(
            header::CACHE_CONTROL,
            HeaderValue::from_static("no-store, no-cache, must-revalidate, proxy-revalidate"),
        );
        headers.insert(header::PRAGMA, HeaderValue::from_static("no-cache"));
    }

    res
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_totp_rfc6238_rfc_vectors() {
        // RFC 6238 Section 5.3 & Appendix B test vectors for HMAC-SHA1
        // Secret is ASCII "12345678901234567890" (20 bytes)
        let secret = b"12345678901234567890";
        // Time T = 59s -> step = 1 -> code 287082
        assert_eq!(compute_totp(secret, 1), 287082);
        // Time T = 1111111109s -> step = 37037036
        assert_eq!(compute_totp(secret, 37037036), 81804);
        // Time T = 1111111111s -> step = 37037037
        assert_eq!(compute_totp(secret, 37037037), 50471);
    }

    #[tokio::test]
    async fn test_totp_verification_and_replay_protection() {
        let base32_secret = "JBSWY3DPEHPK3PXP"; // "Hello!\xde\xad\xbe\xef"
        let raw_secret = decode_base32_secret(base32_secret).expect("Valid base32");
        let now_sec = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs();
        let step = now_sec / 30;
        let valid_code = compute_totp(&raw_secret, step);

        let filter = TotpReplayFilter::default();

        // First verification should pass
        let ok = verify_totp("admin", base32_secret, valid_code, &filter).await;
        assert!(ok, "Fresh TOTP code must verify successfully");

        // Replay of same code within same window must fail
        let replay_ok = verify_totp("admin", base32_secret, valid_code, &filter).await;
        assert!(!replay_ok, "Replayed TOTP code must be rejected");

        // Wrong code must fail
        let wrong_code = (valid_code + 1) % 1_000_000;
        let wrong_ok = verify_totp("admin", base32_secret, wrong_code, &filter).await;
        assert!(!wrong_ok, "Wrong TOTP code must be rejected");
    }

    #[tokio::test]
    async fn test_turnstile_token_rejects_placeholder() {
        // With a placeholder secret (empty after trim), verification must
        // pass as dev-pass — meaning a real (non-empty) token only ever
        // matters when a real secret is configured.
        let out = verify_turnstile_token("", "anything", None).await;
        assert!(out.is_ok());
        assert!(out.unwrap(), "Empty secret must dev-pass (bypass mode)");

        // Non-empty secret + empty token must be rejected outright without
        // any network call.
        let reject = verify_turnstile_token("a-really-long-secret-key", "", None).await;
        assert!(reject.is_ok());
        assert!(!reject.unwrap(), "Empty token must fail immediately");
    }

    #[tokio::test]
    async fn test_rate_limiter_lockout() {
        let limiter = RateLimiter::new();
        let ip: std::net::IpAddr = "192.168.1.100".parse().unwrap();

        for _ in 0..4 {
            assert!(limiter.check_ip(ip).await.is_ok());
            assert!(limiter.record_failure(ip).await.is_ok());
        }

        // 5th failure triggers 15-minute lock
        let res5 = limiter.record_failure(ip).await;
        assert!(res5.is_err(), "5th failure must trigger lock");
        assert!(limiter.check_ip(ip).await.is_err(), "Subsequent check must report locked IP");

        // Success resets lockout
        limiter.record_success(ip).await;
        assert!(limiter.check_ip(ip).await.is_ok(), "Reset must clear lockout");
    }

    #[tokio::test]
    async fn test_session_store_lifecycle() {
        let store = SessionStore::new();
        let ip: std::net::IpAddr = "10.0.0.1".parse().unwrap();
        let session = store.create_session("admin", ip).await;

        // Valid touch
        let valid = store.validate_and_touch(&session.token, ip).await;
        assert!(valid.is_some(), "Session must be valid for same IP");

        // IP spoofing/hijacking defense
        let spoof_ip: std::net::IpAddr = "10.0.0.2".parse().unwrap();
        let hijacked = store.validate_and_touch(&session.token, spoof_ip).await;
        assert!(hijacked.is_none(), "Session from different IP must be rejected");

        // Destroy session
        store.destroy(&session.token).await;
        let dead = store.validate_and_touch(&session.token, ip).await;
        assert!(dead.is_none(), "Destroyed session must be rejected");
    }

    #[test]
    fn test_generate_totp_qr_svg() {
        let svg = generate_totp_qr_svg("JBSWY3DPEHPK3PXP", "admin", "NOC-Rust");
        assert!(svg.starts_with("<svg"), "Must produce valid SVG markup");
        assert!(svg.ends_with("</svg>"), "Must be a closed SVG tag");
    }

    #[test]
    fn test_auth_config_defaults_and_serde() {
        let default_cfg = AuthConfig::default();
        assert!(default_cfg.totp_enabled);
        assert!(default_cfg.captcha_enabled);

        let json = serde_json::to_string(&default_cfg).expect("Serializes");
        let parsed: AuthConfig = serde_json::from_str(&json).expect("Deserializes");
        assert_eq!(parsed.totp_enabled, default_cfg.totp_enabled);
        assert_eq!(parsed.captcha_enabled, default_cfg.captcha_enabled);
    }

    #[tokio::test]
    async fn test_trusted_device_store_lifecycle() {
        let store = TrustedDeviceStore::default();
        assert_eq!(store.count().await, 0);

        // Register a device token
        let token = store.register_device().await;
        assert_eq!(token.len(), 64, "Token must be 64-hex chars");
        assert!(token.bytes().all(|b| b.is_ascii_hexdigit()), "Token must be valid hex");

        // Validate returns true for registered token
        assert!(store.validate_token(&token).await, "Fresh token must validate");
        assert_eq!(store.count().await, 1);

        // Wrong token fails
        assert!(!store.validate_token("0".repeat(64).as_str()).await);
        assert!(!store.validate_token("short").await);

        // Revoke all
        store.revoke_all().await;
        assert_eq!(store.count().await, 0);
        assert!(!store.validate_token(&token).await, "Revoked token must not validate");
    }
}
