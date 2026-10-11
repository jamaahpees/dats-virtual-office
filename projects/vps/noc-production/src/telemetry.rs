use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::State;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::sync::Arc;
use std::time::Duration;
use sysinfo::{Disks, Networks, System};
use tokio::sync::{broadcast, RwLock};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DiskMetric {
    pub name: String,
    pub mount_point: String,
    pub total_bytes: u64,
    pub available_bytes: u64,
    pub used_bytes: u64,
    pub usage_pct: f32,
    pub file_system: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LocalTelemetry {
    pub hostname: String,
    pub os_name: String,
    pub os_version: String,
    pub uptime_seconds: u64,
    pub cpu_usage_pct: f32,
    pub cpu_count: usize,
    pub total_ram_bytes: u64,
    pub used_ram_bytes: u64,
    pub free_ram_bytes: u64,
    pub ram_usage_pct: f32,
    pub total_swap_bytes: u64,
    pub used_swap_bytes: u64,
    pub disks: Vec<DiskMetric>,
    pub rx_bytes_per_sec: u64,
    pub tx_bytes_per_sec: u64,
    pub total_rx_bytes: u64,
    pub total_tx_bytes: u64,
}

#[derive(Clone)]
pub struct TelemetryState {
    pub latest: Arc<RwLock<Option<LocalTelemetry>>>,
    pub tx_broadcast: broadcast::Sender<LocalTelemetry>,
}

impl TelemetryState {
    pub fn new() -> Self {
        let (tx, _) = broadcast::channel(16);
        Self {
            latest: Arc::new(RwLock::new(None)),
            tx_broadcast: tx,
        }
    }
}

pub async fn run_telemetry_loop(state: TelemetryState) {
    let mut sys = System::new();
    let mut networks = Networks::new_with_refreshed_list();
    let mut prev_rx: u64 = 0;
    let mut prev_tx: u64 = 0;

    let mut interval = tokio::time::interval(Duration::from_secs(2));

    loop {
        interval.tick().await;

        sys.refresh_cpu_usage();
        sys.refresh_memory();
        networks.refresh(true);

        let disks_raw = Disks::new_with_refreshed_list();
        let mut disks = Vec::new();
        for d in &disks_raw {
            let total = d.total_space();
            let avail = d.available_space();
            let used = total.saturating_sub(avail);
            let pct = if total > 0 {
                (used as f32 / total as f32) * 100.0
            } else {
                0.0
            };
            disks.push(DiskMetric {
                name: d.name().to_string_lossy().to_string(),
                mount_point: d.mount_point().to_string_lossy().to_string(),
                total_bytes: total,
                available_bytes: avail,
                used_bytes: used,
                usage_pct: pct,
                file_system: d.file_system().to_string_lossy().to_string(),
            });
        }

        let mut total_rx: u64 = 0;
        let mut total_tx: u64 = 0;
        for (_name, data) in &networks {
            total_rx += data.total_received();
            total_tx += data.total_transmitted();
        }

        let rx_rate = total_rx.saturating_sub(prev_rx) / 2;
        let tx_rate = total_tx.saturating_sub(prev_tx) / 2;
        prev_rx = total_rx;
        prev_tx = total_tx;

        let total_ram = sys.total_memory();
        let used_ram = sys.used_memory();
        let free_ram = sys.free_memory();
        let ram_pct = if total_ram > 0 {
            (used_ram as f32 / total_ram as f32) * 100.0
        } else {
            0.0
        };

        let metrics = LocalTelemetry {
            hostname: System::host_name().unwrap_or_else(|| "Unknown".into()),
            os_name: System::name().unwrap_or_else(|| "Windows".into()),
            os_version: System::os_version().unwrap_or_else(|| "11".into()),
            uptime_seconds: System::uptime(),
            cpu_usage_pct: sys.global_cpu_usage(),
            cpu_count: sys.cpus().len(),
            total_ram_bytes: total_ram,
            used_ram_bytes: used_ram,
            free_ram_bytes: free_ram,
            ram_usage_pct: ram_pct,
            total_swap_bytes: sys.total_swap(),
            used_swap_bytes: sys.used_swap(),
            disks,
            rx_bytes_per_sec: rx_rate,
            tx_bytes_per_sec: tx_rate,
            total_rx_bytes: total_rx,
            total_tx_bytes: total_tx,
        };

        {
            let mut w = state.latest.write().await;
            *w = Some(metrics.clone());
        }

        let _ = state.tx_broadcast.send(metrics);
    }
}

pub async fn get_local_telemetry_handler(
    State(state): State<TelemetryState>,
) -> impl IntoResponse {
    let r = state.latest.read().await;
    match &*r {
        Some(t) => axum::Json(t.clone()).into_response(),
        None => (
            axum::http::StatusCode::SERVICE_UNAVAILABLE,
            "Collecting telemetry...",
        )
            .into_response(),
    }
}

pub async fn telemetry_ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<TelemetryState>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_telemetry_socket(socket, state))
}

async fn handle_telemetry_socket(mut socket: WebSocket, state: TelemetryState) {
    if let Some(initial) = state.latest.read().await.clone() {
        if let Ok(json) = serde_json::to_string(&initial) {
            if socket.send(Message::Text(json)).await.is_err() {
                return;
            }
        }
    }

    let mut rx = state.tx_broadcast.subscribe();
    while let Ok(metrics) = rx.recv().await {
        if let Ok(json) = serde_json::to_string(&metrics) {
            if socket.send(Message::Text(json)).await.is_err() {
                break;
            }
        }
    }
}
