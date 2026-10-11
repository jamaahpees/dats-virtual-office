use crate::inventory::NodeInfo;
use crate::ssh::SshSession;
use crate::telemetry::{LocalTelemetry, TelemetryState};
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tokio::sync::RwLock;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProcessItem {
    pub pid: u32,
    pub user: String,
    pub pri: String,
    pub ni: String,
    pub virt: String,
    pub res: String,
    pub state: String,
    pub cpu_pct: f32,
    pub mem_pct: f32,
    pub time: String,
    pub command: String,
}

pub fn format_bytes(bytes: u64) -> String {
    if bytes >= 1024 * 1024 * 1024 {
        format!("{:.1}G", bytes as f64 / (1024.0 * 1024.0 * 1024.0))
    } else if bytes >= 1024 * 1024 {
        format!("{:.1}M", bytes as f64 / (1024.0 * 1024.0))
    } else if bytes >= 1024 {
        format!("{:.0}K", bytes as f64 / 1024.0)
    } else {
        format!("{}B", bytes)
    }
}

pub fn format_kb(kb: u64) -> String {
    format_bytes(kb * 1024)
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DiskItem {
    pub mount: String,
    pub total_mb: u64,
    pub used_mb: u64,
    pub free_mb: u64,
    pub pct: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CurvePoint {
    pub timestamp: u64,
    pub cpu_pct: f32,
    pub mem_pct: f32,
    pub rx_kbps: f32,
    pub tx_kbps: f32,
    pub load_1m: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NodeMetrics {
    pub node_id: i64,
    pub hostname: String,
    pub status: String,
    pub uptime_seconds: u64,
    pub load_1m: f32,
    pub load_5m: f32,
    pub load_15m: f32,
    pub cpu_pct: f32,
    pub mem_total_mb: u64,
    pub mem_used_mb: u64,
    pub mem_pct: f32,
    pub swap_total_mb: u64,
    pub swap_used_mb: u64,
    pub net_rx_kbps: f32,
    pub net_tx_kbps: f32,
    pub disks: Vec<DiskItem>,
    pub processes: Vec<ProcessItem>,
    pub os_name: String,
    pub kernel_version: String,
    pub history: Vec<CurvePoint>,
}

#[derive(Clone)]
pub struct NodeMetricsState {
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
    pub telemetry: TelemetryState,
    pub history_map: Arc<RwLock<HashMap<i64, Vec<CurvePoint>>>>,
    pub prev_net_map: Arc<RwLock<HashMap<i64, (u64, u64, SystemTime)>>>,
}

impl NodeMetricsState {
    pub fn new(nodes: Arc<RwLock<Vec<NodeInfo>>>, telemetry: TelemetryState) -> Self {
        Self {
            nodes,
            telemetry,
            history_map: Arc::new(RwLock::new(HashMap::new())),
            prev_net_map: Arc::new(RwLock::new(HashMap::new())),
        }
    }
}

pub fn parse_remote_output(
    node_id: i64,
    hostname: &str,
    raw: &str,
    prev_net: Option<(u64, u64, SystemTime)>,
) -> (NodeMetrics, u64, u64, SystemTime) {
    let mut uptime_seconds: u64 = 0;
    let mut load_1m: f32 = 0.0;
    let mut load_5m: f32 = 0.0;
    let mut load_15m: f32 = 0.0;

    let mut mem_total_kb: u64 = 0;
    let mut mem_avail_kb: u64 = 0;
    let mut mem_free_kb: u64 = 0;
    let mut swap_total_kb: u64 = 0;
    let mut swap_free_kb: u64 = 0;

    let mut total_rx_bytes: u64 = 0;
    let mut total_tx_bytes: u64 = 0;

    let mut disks = Vec::new();
    let mut processes = Vec::new();
    let mut kernel_version = String::new();
    let mut os_name = String::new();

    let mut current_section = "";
    let mut section_lines: HashMap<&str, Vec<&str>> = HashMap::new();

    for line in raw.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with("===") && trimmed.ends_with("===") && trimmed.len() > 6 {
            current_section = &trimmed[3..trimmed.len() - 3];
            section_lines.entry(current_section).or_default();
        } else if !current_section.is_empty() {
            section_lines.entry(current_section).or_default().push(line);
        }
    }

    if let Some(lines) = section_lines.get("UPTIME") {
        if let Some(first_line) = lines.first() {
            if let Some(first) = first_line.split_whitespace().next() {
                if let Ok(val) = first.parse::<f64>() {
                    uptime_seconds = val as u64;
                }
            }
        }
    }

    if let Some(lines) = section_lines.get("LOADAVG") {
        if let Some(first_line) = lines.first() {
            let parts: Vec<&str> = first_line.split_whitespace().collect();
            if parts.len() >= 3 {
                load_1m = parts[0].parse().unwrap_or(0.0);
                load_5m = parts[1].parse().unwrap_or(0.0);
                load_15m = parts[2].parse().unwrap_or(0.0);
            }
        }
    }

    if let Some(lines) = section_lines.get("MEMINFO") {
        for line in lines {
            let parts: Vec<&str> = line.split(':').collect();
            if parts.len() == 2 {
                let k = parts[0].trim();
                let v = parts[1]
                    .trim()
                    .split_whitespace()
                    .next()
                    .unwrap_or("0")
                    .parse::<u64>()
                    .unwrap_or(0);
                match k {
                    "MemTotal" => mem_total_kb = v,
                    "MemAvailable" => mem_avail_kb = v,
                    "MemFree" => mem_free_kb = v,
                    "SwapTotal" => swap_total_kb = v,
                    "SwapFree" => swap_free_kb = v,
                    _ => {}
                }
            }
        }
    }

    if let Some(lines) = section_lines.get("NET") {
        for line in lines.iter().skip(2) {
            let cols: Vec<&str> = line.split_whitespace().collect();
            if cols.len() >= 10 {
                let rx = cols[1].parse::<u64>().unwrap_or(0);
                let tx = cols[9].parse::<u64>().unwrap_or(0);
                let iface = cols[0].trim_end_matches(':');
                if iface != "lo" {
                    total_rx_bytes += rx;
                    total_tx_bytes += tx;
                }
            }
        }
    }

    if let Some(lines) = section_lines.get("DF") {
        for line in lines.iter().skip(1) {
            let cols: Vec<&str> = line.split_whitespace().collect();
            if cols.len() >= 6 {
                let total_mb = cols[1].parse::<u64>().unwrap_or(0);
                let used_mb = cols[2].parse::<u64>().unwrap_or(0);
                let free_mb = cols[3].parse::<u64>().unwrap_or(0);
                let cap_str = cols[4].trim_end_matches('%');
                let pct = cap_str.parse::<f32>().unwrap_or(0.0);
                let mount = cols[5].to_string();
                disks.push(DiskItem {
                    mount,
                    total_mb,
                    used_mb,
                    free_mb,
                    pct,
                });
            }
        }
    }

    if let Some(lines) = section_lines.get("PS") {
        for line in lines.iter().skip(1) {
            let cols: Vec<&str> = line.split_whitespace().collect();
            if cols.len() >= 11 {
                let pid = cols[0].parse::<u32>().unwrap_or(0);
                let user = cols[1].to_string();
                let pri = cols[2].to_string();
                let ni = cols[3].to_string();
                let vsz_kb = cols[4].parse::<u64>().unwrap_or(0);
                let rss_kb = cols[5].parse::<u64>().unwrap_or(0);
                let state = cols[6].to_string();
                let cpu = cols[7].parse::<f32>().unwrap_or(0.0);
                let mem = cols[8].parse::<f32>().unwrap_or(0.0);
                let time = cols[9].to_string();
                let command = cols[10..].join(" ");
                processes.push(ProcessItem {
                    pid,
                    user,
                    pri,
                    ni,
                    virt: format_kb(vsz_kb),
                    res: format_kb(rss_kb),
                    state,
                    cpu_pct: cpu,
                    mem_pct: mem,
                    time,
                    command,
                });
            }
        }
    }

    if let Some(lines) = section_lines.get("OS") {
        if !lines.is_empty() {
            kernel_version = lines[0].to_string();
        }
        if lines.len() > 1 {
            let pretty = lines[1]
                .replace("PRETTY_NAME=", "")
                .replace('"', "")
                .trim()
                .to_string();
            os_name = pretty;
        }
    }

    let now = SystemTime::now();
    let mut net_rx_kbps: f32 = 0.0;
    let mut net_tx_kbps: f32 = 0.0;

    if let Some((prx, ptx, ptime)) = prev_net {
        if let Ok(duration) = now.duration_since(ptime) {
            let secs = duration.as_secs_f32().max(0.1);
            net_rx_kbps = (total_rx_bytes.saturating_sub(prx) as f32 / 1024.0) / secs;
            net_tx_kbps = (total_tx_bytes.saturating_sub(ptx) as f32 / 1024.0) / secs;
        }
    }

    let mem_total_mb = mem_total_kb / 1024;
    let actual_used_kb = if mem_avail_kb > 0 {
        mem_total_kb.saturating_sub(mem_avail_kb)
    } else {
        mem_total_kb.saturating_sub(mem_free_kb)
    };
    let mem_used_mb = actual_used_kb / 1024;
    let mem_pct = if mem_total_kb > 0 {
        (actual_used_kb as f32 / mem_total_kb as f32) * 100.0
    } else {
        0.0
    };

    let swap_total_mb = swap_total_kb / 1024;
    let swap_used_mb = swap_total_kb.saturating_sub(swap_free_kb) / 1024;

    // Approximate CPU from load average & processes
    let cpu_pct = processes.iter().map(|p| p.cpu_pct).sum::<f32>().min(100.0).max(load_1m * 10.0).min(100.0);

    let metrics = NodeMetrics {
        node_id,
        hostname: hostname.to_string(),
        status: "online".to_string(),
        uptime_seconds,
        load_1m,
        load_5m,
        load_15m,
        cpu_pct,
        mem_total_mb,
        mem_used_mb,
        mem_pct,
        swap_total_mb,
        swap_used_mb,
        net_rx_kbps,
        net_tx_kbps,
        disks,
        processes,
        os_name: if os_name.is_empty() { "Linux".to_string() } else { os_name },
        kernel_version,
        history: Vec::new(),
    };

    (metrics, total_rx_bytes, total_tx_bytes, now)
}

pub fn convert_local_telemetry_to_metrics(
    node_id: i64,
    t: &LocalTelemetry,
) -> NodeMetrics {
    let disks = t
        .disks
        .iter()
        .map(|d| DiskItem {
            mount: d.mount_point.clone(),
            total_mb: d.total_bytes / (1024 * 1024),
            used_mb: d.used_bytes / (1024 * 1024),
            free_mb: d.available_bytes / (1024 * 1024),
            pct: d.usage_pct,
        })
        .collect();

    let mut processes = Vec::new();
    let mut sys = sysinfo::System::new();
    sys.refresh_processes(sysinfo::ProcessesToUpdate::All, true);
    let mut procs_vec: Vec<_> = sys.processes().iter().collect();
    procs_vec.sort_by(|a, b| {
        b.1.cpu_usage()
            .partial_cmp(&a.1.cpu_usage())
            .unwrap_or(std::cmp::Ordering::Equal)
    });
    procs_vec.truncate(30);

    for (pid, proc) in procs_vec {
        let cpu = proc.cpu_usage();
        let mem_bytes = proc.memory();
        let virt_bytes = proc.virtual_memory();
        let mem_pct = if t.total_ram_bytes > 0 {
            (mem_bytes as f32 / t.total_ram_bytes as f32) * 100.0
        } else {
            0.0
        };
        let cmd = if !proc.cmd().is_empty() {
            proc.cmd()
                .iter()
                .map(|s| s.to_string_lossy().to_string())
                .collect::<Vec<_>>()
                .join(" ")
        } else {
            proc.name().to_string_lossy().to_string()
        };
        let run_sec = proc.run_time();
        let time_str = format!("{:02}:{:02}", run_sec / 60, run_sec % 60);

        processes.push(ProcessItem {
            pid: pid.as_u32(),
            user: "SYSTEM".to_string(),
            pri: "20".to_string(),
            ni: "0".to_string(),
            virt: format_bytes(virt_bytes),
            res: format_bytes(mem_bytes),
            state: "S".to_string(),
            cpu_pct: cpu,
            mem_pct,
            time: time_str,
            command: cmd,
        });
    }

    NodeMetrics {
        node_id,
        hostname: t.hostname.clone(),
        status: "online".to_string(),
        uptime_seconds: t.uptime_seconds,
        load_1m: (t.cpu_usage_pct / 100.0) * (t.cpu_count as f32),
        load_5m: (t.cpu_usage_pct / 100.0) * (t.cpu_count as f32),
        load_15m: (t.cpu_usage_pct / 100.0) * (t.cpu_count as f32),
        cpu_pct: t.cpu_usage_pct,
        mem_total_mb: t.total_ram_bytes / (1024 * 1024),
        mem_used_mb: t.used_ram_bytes / (1024 * 1024),
        mem_pct: t.ram_usage_pct,
        swap_total_mb: t.total_swap_bytes / (1024 * 1024),
        swap_used_mb: t.used_swap_bytes / (1024 * 1024),
        net_rx_kbps: t.rx_bytes_per_sec as f32 / 1024.0,
        net_tx_kbps: t.tx_bytes_per_sec as f32 / 1024.0,
        disks,
        processes,
        os_name: format!("{} {}", t.os_name, t.os_version),
        kernel_version: "Windows NT 10.0".to_string(),
        history: Vec::new(),
    }
}

pub async fn collect_node_metrics(
    node_id: i64,
    state: &NodeMetricsState,
) -> Result<NodeMetrics, Box<dyn std::error::Error + Send + Sync>> {
    let nodes = state.nodes.read().await;
    let node = nodes.iter().find(|n| n.id == node_id).cloned();
    drop(nodes);

    let Some(node) = node else {
        return Err(format!("Node {} not found", node_id).into());
    };

    // If local Windows PC (id == 2 or hostname == hanz)
    if node.id == 2 || node.hostname.eq_ignore_ascii_case("hanz") {
        let local_opt = state.telemetry.latest.read().await.clone();
        if let Some(local) = local_opt {
            let mut metrics = convert_local_telemetry_to_metrics(node.id, &local);
            let ts = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_secs();

            let mut hist_lock = state.history_map.write().await;
            let hist = hist_lock.entry(node.id).or_insert_with(Vec::new);
            hist.push(CurvePoint {
                timestamp: ts,
                cpu_pct: metrics.cpu_pct,
                mem_pct: metrics.mem_pct,
                rx_kbps: metrics.net_rx_kbps,
                tx_kbps: metrics.net_tx_kbps,
                load_1m: metrics.load_1m,
            });
            if hist.len() > 30 {
                hist.remove(0);
            }
            metrics.history = hist.clone();
            return Ok(metrics);
        }
    }

    // Remote Linux node over SSH (quoted delimiters to support bash, sh, and zsh)
    let cmd = "echo \"===UPTIME===\"; cat /proc/uptime; echo \"===LOADAVG===\"; cat /proc/loadavg; echo \"===MEMINFO===\"; grep -E \"^(MemTotal|MemFree|MemAvailable|Buffers|Cached|SwapTotal|SwapFree):\" /proc/meminfo; echo \"===NET===\"; cat /proc/net/dev; echo \"===DF===\"; df -m -P -x tmpfs -x devtmpfs -x squashfs -x overlay; echo \"===PS===\"; ps -eo pid,user,pri,ni,vsz,rss,stat,pcpu,pmem,time,args --sort=-%cpu | head -n 30; echo \"===OS===\"; uname -srm; grep PRETTY_NAME /etc/os-release";

    let raw = SshSession::exec(&node, cmd).await?;
    let prev = {
        let p_lock = state.prev_net_map.read().await;
        p_lock.get(&node_id).copied()
    };

    let (mut metrics, cur_rx, cur_tx, cur_time) =
        parse_remote_output(node.id, &node.hostname, &raw, prev);

    {
        let mut p_lock = state.prev_net_map.write().await;
        p_lock.insert(node_id, (cur_rx, cur_tx, cur_time));
    }

    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();

    let mut hist_lock = state.history_map.write().await;
    let hist = hist_lock.entry(node.id).or_insert_with(Vec::new);
    hist.push(CurvePoint {
        timestamp: ts,
        cpu_pct: metrics.cpu_pct,
        mem_pct: metrics.mem_pct,
        rx_kbps: metrics.net_rx_kbps,
        tx_kbps: metrics.net_tx_kbps,
        load_1m: metrics.load_1m,
    });
    if hist.len() > 30 {
        hist.remove(0);
    }
    metrics.history = hist.clone();

    Ok(metrics)
}

pub async fn get_node_metrics_handler(
    Path(id): Path<i64>,
    State(state): State<NodeMetricsState>,
) -> impl IntoResponse {
    match collect_node_metrics(id, &state).await {
        Ok(metrics) => axum::Json(metrics).into_response(),
        Err(e) => (
            StatusCode::INTERNAL_SERVER_ERROR,
            format!("Failed to collect metrics: {}", e),
        )
            .into_response(),
    }
}

pub async fn node_metrics_ws_handler(
    Path(id): Path<i64>,
    ws: WebSocketUpgrade,
    State(state): State<NodeMetricsState>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_node_metrics_socket(socket, id, state))
}

async fn handle_node_metrics_socket(mut socket: WebSocket, id: i64, state: NodeMetricsState) {
    let mut interval = tokio::time::interval(Duration::from_secs(2));

    loop {
        interval.tick().await;

        match collect_node_metrics(id, &state).await {
            Ok(metrics) => {
                if let Ok(json) = serde_json::to_string(&metrics) {
                    if socket.send(Message::Text(json)).await.is_err() {
                        break;
                    }
                }
            }
            Err(_) => {
                // If node is unreachable, wait and retry
            }
        }
    }
}
