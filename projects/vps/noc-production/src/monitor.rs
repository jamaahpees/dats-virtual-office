use crate::inventory::NodeInfo;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::State;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tokio::net::TcpStream;
use tokio::sync::{broadcast, RwLock};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NodeHealth {
    pub node_id: i64,
    pub hostname: String,
    pub ip: String,
    pub port: u16,
    pub status: String,
    pub latency_ms: Option<u64>,
}

#[derive(Clone)]
pub struct MonitorState {
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
    pub health: Arc<RwLock<Vec<NodeHealth>>>,
    pub tx_broadcast: broadcast::Sender<Vec<NodeHealth>>,
}

impl MonitorState {
    pub fn new(nodes: Arc<RwLock<Vec<NodeInfo>>>) -> Self {
        let (tx, _) = broadcast::channel(16);
        Self {
            nodes,
            health: Arc::new(RwLock::new(Vec::new())),
            tx_broadcast: tx,
        }
    }
}

pub async fn run_probe_loop(state: MonitorState) {
    let mut interval = tokio::time::interval(Duration::from_secs(5));

    loop {
        interval.tick().await;

        let nodes = state.nodes.read().await.clone();
        let mut health_list = Vec::new();

        for node in nodes {
            let target = format!("{}:{}", node.ssh_host, node.ssh_port);
            let start = Instant::now();

            let (status, latency_ms) = match tokio::time::timeout(
                Duration::from_millis(1500),
                TcpStream::connect(&target),
            )
            .await
            {
                Ok(Ok(_stream)) => {
                    let elapsed = start.elapsed().as_millis() as u64;
                    ("online".to_string(), Some(elapsed))
                }
                _ => ("offline".to_string(), None),
            };

            health_list.push(NodeHealth {
                node_id: node.id,
                hostname: node.hostname,
                ip: node.ssh_host,
                port: node.ssh_port,
                status,
                latency_ms,
            });
        }

        {
            let mut h_lock = state.health.write().await;
            *h_lock = health_list.clone();
        }

        let _ = state.tx_broadcast.send(health_list);
    }
}

pub async fn monitor_ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<MonitorState>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_monitor_socket(socket, state))
}

async fn handle_monitor_socket(mut socket: WebSocket, state: MonitorState) {
    let initial_health = state.health.read().await.clone();
    if let Ok(json) = serde_json::to_string(&initial_health) {
        if socket.send(Message::Text(json)).await.is_err() {
            return;
        }
    }

    let mut rx = state.tx_broadcast.subscribe();
    while let Ok(health_list) = rx.recv().await {
        if let Ok(json) = serde_json::to_string(&health_list) {
            if socket.send(Message::Text(json)).await.is_err() {
                break;
            }
        }
    }
}
