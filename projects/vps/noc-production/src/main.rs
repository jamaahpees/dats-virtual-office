pub mod ai_fix;
pub mod auth;
pub mod cve;
pub mod decision_exec;
pub mod inventory;
pub mod monitor;
pub mod noc_key;
pub mod node_metrics;
pub mod pending;
pub mod safeguard;
pub mod ssh;
pub mod telemetry;
pub mod ws;

use axum::extract::State;
use axum::http::{header, StatusCode};
use axum::middleware::{from_fn, from_fn_with_state};
use axum::response::IntoResponse;
use axum::routing::{get, post};
use axum::Router;
use rust_embed::RustEmbed;
use std::net::SocketAddr;
use std::sync::Arc;
use tokio::sync::RwLock;
use tracing::info;

#[derive(RustEmbed)]
#[folder = "src/assets/"]
struct Assets;

fn get_mime_type(path: &str) -> &'static str {
    if path.ends_with(".html") {
        "text/html; charset=utf-8"
    } else if path.ends_with(".js") {
        "application/javascript; charset=utf-8"
    } else if path.ends_with(".css") {
        "text/css; charset=utf-8"
    } else if path.ends_with(".json") {
        "application/json"
    } else {
        "application/octet-stream"
    }
}

async fn index_handler() -> impl IntoResponse {
    match Assets::get("index.html") {
        Some(content) => (
            [(header::CONTENT_TYPE, "text/html; charset=utf-8")],
            content.data,
        )
            .into_response(),
        None => (StatusCode::NOT_FOUND, "index.html not found").into_response(),
    }
}

async fn asset_handler(axum::extract::Path(path): axum::extract::Path<String>) -> impl IntoResponse {
    match Assets::get(&path) {
        Some(content) => ([(header::CONTENT_TYPE, get_mime_type(&path))], content.data).into_response(),
        None => (StatusCode::NOT_FOUND, "File not found").into_response(),
    }
}

async fn api_nodes_handler(
    State(nodes): State<Arc<RwLock<Vec<inventory::NodeInfo>>>>,
) -> impl IntoResponse {
    let list = nodes.read().await.clone();
    axum::Json(list)
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
    tracing_subscriber::fmt::init();

    // Load noc-rust/.env (AI credentials, NOC master key path). Absent file is
    // fine: AI routes report disabled and the key path simply goes unused.
    dotenvy::dotenv().ok();

    let raw_nodes = inventory::load_inventory();
    println!("Loaded {} inventory nodes", raw_nodes.len());

    let nodes = Arc::new(RwLock::new(raw_nodes));

    // Monitor State and background TCP ping loop
    let monitor_state = monitor::MonitorState::new(nodes.clone());
    tokio::spawn(monitor::run_probe_loop(monitor_state.clone()));

    // Local NOC Telemetry State and background 2s collector
    let telemetry_state = telemetry::TelemetryState::new();
    tokio::spawn(telemetry::run_telemetry_loop(telemetry_state.clone()));

    // Node Metrics State (per-node curves, top processes, disks)
    let node_metrics_state = node_metrics::NodeMetricsState::new(nodes.clone(), telemetry_state.clone());

    // Agentless CVE Scanner State
    let cve_state = cve::CveState::new(nodes.clone());

    // AI-assisted remediation (safeguarded) + NOC master key enrollment
    // Keputusan Tertunda: durable per-VPS record of every safeguard refusal.
    // Contains no SSH path — confirming a decision records it, never runs it.
    let pending_state = pending::PendingState::new(nodes.clone(), cve_state.clone());
    let ai_fix_state =
        ai_fix::AiFixState::new(nodes.clone(), cve_state.clone(), pending_state.clone());
    let noc_key_state = noc_key::NocKeyState::new(nodes.clone());
    if ai_fix_state.config.enabled {
        println!(
            "  AI remediation: ENABLED (model {}) - safeguard STRICT",
            ai_fix_state.config.model
        );
    } else {
        println!("  AI remediation: disabled (set NOC_AI_* in noc-rust/.env)");
    }
    match noc_key::public_key_line() {
        Ok(_) => println!("  NOC master key: loaded ({})", noc_key::key_comment()),
        Err(e) => println!("  NOC master key: not ready - {}", e),
    }
    {
        let restored = pending_state.store.read().await.len();
        println!(
            "  Keputusan tertunda: {} tercatat (eksekusi AI diizinkan jika dikonfirmasi)",
            restored
        );
    }

    // Terminal WS AppState
    let terminal_state = Arc::new(ws::AppState {
        nodes: nodes.clone(),
    });

    // Auth & Security Layer
    let admin_pass = std::env::var("NOC_ADMIN_PASSWORD").unwrap_or_else(|_| "1@241223".to_string());
    let totp_secret = std::env::var("NOC_TOTP_SECRET").unwrap_or_else(|_| "JBSWY3DPEHPK3PXP".to_string());
    let session_secret = std::env::var("NOC_SESSION_SECRET")
        .unwrap_or_else(|_| "noc_rust_master_secret_2026_cryptokey_32b!".to_string())
        .into_bytes();
    let turnstile_sitekey = std::env::var("NOC_TURNSTILE_SITEKEY").unwrap_or_default();
    let turnstile_secret = std::env::var("NOC_TURNSTILE_SECRET").unwrap_or_default();

    let auth_config = Arc::new(RwLock::new(auth::AuthConfig::load_or_init()));
    let trusted_devices = auth::TrustedDeviceStore::load_or_init();

    let auth_state = auth::AuthState {
        server_secret: Arc::new(session_secret),
        sessions: auth::SessionStore::new(),
        limiter: auth::RateLimiter::new(),
        totp_filter: auth::TotpReplayFilter::default(),
        admin_password: Arc::new(admin_pass),
        admin_totp_secret: Arc::new(totp_secret),
        config: auth_config,
        trusted_devices,
        turnstile_sitekey: Arc::new(turnstile_sitekey),
        turnstile_secret: Arc::new(turnstile_secret),
    };

    println!("  Auth Gateway: ENABLED (Password + Cloudflare Turnstile + RFC 6238 TOTP)");

    let app = Router::new()
        // Public / Whitelisted endpoints
        .route("/api/auth/turnstile-sitekey", get(auth::turnstile_sitekey_handler))
        .route("/api/auth/login", post(auth::login_handler))
        .route("/api/auth/logout", post(auth::logout_handler))
        .route("/api/auth/status", get(auth::auth_status_handler))
        .route("/api/auth/public-config", get(auth::public_config_handler))
        .route(
            "/api/auth/settings",
            get(auth::get_auth_settings_handler).post(auth::update_auth_settings_handler),
        )
        .route(
            "/api/auth/trusted-devices/revoke-all",
            post(auth::revoke_all_trusted_devices_handler),
        )
        .with_state(auth_state.clone())
        .route("/", get(index_handler))
        .route("/assets/*path", get(asset_handler))
        // Protected Core API & WebSocket Endpoints
        .route("/api/nodes", get(api_nodes_handler))
        .with_state(nodes)
        .route("/api/telemetry/local", get(telemetry::get_local_telemetry_handler))
        .route("/ws/telemetry", get(telemetry::telemetry_ws_handler))
        .with_state(telemetry_state)
        .route("/api/nodes/:id/metrics", get(node_metrics::get_node_metrics_handler))
        .route("/ws/nodes/:id/metrics", get(node_metrics::node_metrics_ws_handler))
        .with_state(node_metrics_state)
        .route("/api/nodes/:id/cve", get(cve::get_cve_report_handler).post(cve::trigger_cve_scan_handler))
        .with_state(cve_state)
        .route("/api/ai/status", get(ai_fix::ai_status_handler))
        .route("/api/nodes/:id/cve/ai-plan", post(ai_fix::ai_plan_handler))
        .route("/api/nodes/:id/cve/ai-apply", post(ai_fix::ai_apply_handler))
        .with_state(ai_fix_state)
        .route("/api/noc-key/status", get(noc_key::status_handler))
        .route("/api/nodes/:id/noc-key", post(noc_key::enroll_handler))
        .with_state(noc_key_state)
        .route("/api/pending", get(pending::list_all_handler))
        .route("/api/nodes/:id/pending", get(pending::list_node_handler))
        .route("/api/nodes/:id/pending/:did", post(pending::decide_handler))
        .route(
            "/api/nodes/:id/pending/:did/execute",
            post(decision_exec::execute_handler),
        )
        .route(
            "/api/nodes/:id/pending/execute-all",
            post(decision_exec::execute_all_handler),
        )
        .with_state(pending_state)
        .route("/ws/terminal", get(ws::terminal_ws_handler))
        .with_state(terminal_state)
        .route("/ws/monitor", get(monitor::monitor_ws_handler))
        .with_state(monitor_state)
        // Global Layer: 1. Auth Guard (rejects 401 before WS handshake), 2. Security Headers
        .layer(from_fn_with_state(auth_state.clone(), auth::auth_middleware))
        .layer(from_fn(auth::security_headers_middleware));

    let addr = SocketAddr::from(([0, 0, 0, 0], 7777));
    println!("\n============================================================");
    println!("  ⚡ RUST NOC TERMINAL, AAPANEL CURVES & CVE SECURITY AUDIT");
    println!("  Requested Port: 77777 -> Clamped to valid TCP 7777");
    println!("  Binding: 0.0.0.0:7777");
    println!("  Local:     http://127.0.0.1:7777");
    println!("  Tailscale: http://100.98.48.33:7777");
    println!("============================================================\n");

    let listener = tokio::net::TcpListener::bind(addr).await?;
    info!("Server listening on {}", addr);
    axum::serve(listener, app.into_make_service_with_connect_info::<SocketAddr>()).await?;

    Ok(())
}
