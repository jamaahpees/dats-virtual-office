use crate::inventory::NodeInfo;
use crate::ssh::SshSession;
use axum::extract::ws::{Message, WebSocket, WebSocketUpgrade};
use axum::extract::State;
use axum::response::IntoResponse;
use futures_util::{SinkExt, StreamExt};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::Arc;
use tokio::sync::{mpsc, RwLock};
use tracing::warn;

#[derive(Debug, Deserialize)]
#[serde(tag = "type")]
pub enum ClientMessage {
    #[serde(rename = "init")]
    Init {
        session_id: String,
        node_id: i64,
        cols: u32,
        rows: u32,
    },
    #[serde(rename = "stdin")]
    Stdin {
        session_id: String,
        data: String,
    },
    #[serde(rename = "resize")]
    Resize {
        session_id: String,
        cols: u32,
        rows: u32,
    },
    #[serde(rename = "broadcast")]
    Broadcast {
        session_ids: Vec<String>,
        data: String,
    },
    #[serde(rename = "close")]
    Close {
        session_id: String,
    },
}

#[derive(Debug, Serialize)]
#[serde(tag = "type")]
pub enum ServerMessage {
    #[serde(rename = "stdout")]
    Stdout {
        session_id: String,
        data: String,
    },
    #[serde(rename = "connected")]
    Connected {
        session_id: String,
        node_id: i64,
        hostname: String,
    },
    #[serde(rename = "error")]
    Error {
        session_id: String,
        message: String,
    },
    #[serde(rename = "closed")]
    Closed {
        session_id: String,
    },
}

pub enum SessionCommand {
    Data(Vec<u8>),
    Resize(u32, u32),
    Close,
}

struct ActiveSession {
    #[allow(dead_code)]
    node_id: i64,
    tx: mpsc::Sender<SessionCommand>,
}

pub struct AppState {
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
}

pub async fn terminal_ws_handler(
    ws: WebSocketUpgrade,
    State(state): State<Arc<AppState>>,
) -> impl IntoResponse {
    ws.on_upgrade(move |socket| handle_terminal_socket(socket, state))
}

async fn handle_terminal_socket(socket: WebSocket, state: Arc<AppState>) {
    let (mut ws_tx, mut ws_rx) = socket.split();
    let (ws_out_tx, mut ws_out_rx) = mpsc::channel::<ServerMessage>(100);

    // Forward server messages to WebSocket client
    tokio::spawn(async move {
        while let Some(msg) = ws_out_rx.recv().await {
            if let Ok(json) = serde_json::to_string(&msg) {
                if ws_tx.send(Message::Text(json)).await.is_err() {
                    break;
                }
            }
        }
    });

    let sessions: Arc<RwLock<HashMap<String, ActiveSession>>> =
        Arc::new(RwLock::new(HashMap::new()));

    while let Some(Ok(msg)) = ws_rx.next().await {
        match msg {
            Message::Text(text) => {
                let parsed: Result<ClientMessage, _> = serde_json::from_str(&text);
                match parsed {
                    Ok(ClientMessage::Init {
                        session_id,
                        node_id,
                        cols,
                        rows,
                    }) => {
                        let nodes = state.nodes.read().await;
                        let target_node = nodes.iter().find(|n| n.id == node_id).cloned();
                        drop(nodes);

                        let Some(node) = target_node else {
                            let _ = ws_out_tx
                                .send(ServerMessage::Error {
                                    session_id: session_id.clone(),
                                    message: format!("Node ID {} not found", node_id),
                                })
                                .await;
                            continue;
                        };

                        let (tx_cmd, mut rx_cmd) = mpsc::channel::<SessionCommand>(50);
                        sessions.write().await.insert(
                            session_id.clone(),
                            ActiveSession {
                                node_id,
                                tx: tx_cmd,
                            },
                        );

                        let ws_out_tx_clone = ws_out_tx.clone();
                        let session_id_clone = session_id.clone();
                        let sessions_clone = sessions.clone();

                        tokio::spawn(async move {
                            match SshSession::connect(&node, cols, rows).await {
                                Ok(session) => {
                                    let _ = ws_out_tx_clone
                                        .send(ServerMessage::Connected {
                                            session_id: session_id_clone.clone(),
                                            node_id: node.id,
                                            hostname: node.hostname.clone(),
                                        })
                                        .await;

                                    let mut channel = session.channel;

                                    loop {
                                        tokio::select! {
                                            cmd = rx_cmd.recv() => {
                                                match cmd {
                                                    Some(SessionCommand::Data(bytes)) => {
                                                        if channel.data(&bytes[..]).await.is_err() {
                                                            break;
                                                        }
                                                    }
                                                    Some(SessionCommand::Resize(c, r)) => {
                                                        let _ = channel.window_change(c, r, 0, 0).await;
                                                    }
                                                    Some(SessionCommand::Close) | None => {
                                                        break;
                                                    }
                                                }
                                            }
                                            msg = channel.wait() => {
                                                match msg {
                                                    Some(russh::ChannelMsg::Data { data }) => {
                                                        let s = String::from_utf8_lossy(&data).to_string();
                                                        if ws_out_tx_clone
                                                            .send(ServerMessage::Stdout {
                                                                session_id: session_id_clone.clone(),
                                                                data: s,
                                                            })
                                                            .await
                                                            .is_err()
                                                        {
                                                            break;
                                                        }
                                                    }
                                                    Some(russh::ChannelMsg::Eof) | Some(russh::ChannelMsg::Close) | None => {
                                                        break;
                                                    }
                                                    _ => {}
                                                }
                                            }
                                        }
                                    }

                                    let _ = ws_out_tx_clone
                                        .send(ServerMessage::Closed {
                                            session_id: session_id_clone.clone(),
                                        })
                                        .await;
                                    sessions_clone.write().await.remove(&session_id_clone);
                                }
                                Err(err) => {
                                    let _ = ws_out_tx_clone
                                        .send(ServerMessage::Error {
                                            session_id: session_id_clone.clone(),
                                            message: err.to_string(),
                                        })
                                        .await;
                                    sessions_clone.write().await.remove(&session_id_clone);
                                }
                            }
                        });
                    }
                    Ok(ClientMessage::Stdin { session_id, data }) => {
                        let lock = sessions.read().await;
                        if let Some(s) = lock.get(&session_id) {
                            let _ = s.tx.send(SessionCommand::Data(data.into_bytes())).await;
                        }
                    }
                    Ok(ClientMessage::Resize {
                        session_id,
                        cols,
                        rows,
                    }) => {
                        let lock = sessions.read().await;
                        if let Some(s) = lock.get(&session_id) {
                            let _ = s.tx.send(SessionCommand::Resize(cols, rows)).await;
                        }
                    }
                    Ok(ClientMessage::Broadcast { session_ids, data }) => {
                        let bytes = data.into_bytes();
                        let lock = sessions.read().await;
                        for sid in session_ids {
                            if let Some(s) = lock.get(&sid) {
                                let _ = s.tx.send(SessionCommand::Data(bytes.clone())).await;
                            }
                        }
                    }
                    Ok(ClientMessage::Close { session_id }) => {
                        let lock = sessions.read().await;
                        if let Some(s) = lock.get(&session_id) {
                            let _ = s.tx.send(SessionCommand::Close).await;
                        }
                    }
                    Err(e) => {
                        warn!("Failed to parse client message: {}", e);
                    }
                }
            }
            Message::Close(_) => break,
            _ => {}
        }
    }

    // Cleanup all sessions on client disconnect
    let mut lock = sessions.write().await;
    for (_, s) in lock.drain() {
        let _ = s.tx.send(SessionCommand::Close).await;
    }
}
