//! Dedicated NOC master SSH key: one key pair, every server.
//!
//! Purely additive. Existing access mechanisms are never modified: no
//! sshd_config edit, no PasswordAuthentication change, no removal or
//! reordering of existing authorized_keys entries. The enroller only ever
//! APPENDS one line carrying the `noc-rust@hanz` marker, and only when that
//! line is not already present.
//!
//! A node that has not been enrolled yet keeps connecting exactly as before,
//! via the untouched credential chain in `ssh.rs`.

use crate::inventory::NodeInfo;
use crate::safeguard;
use crate::ssh::SshSession;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};
use tokio::sync::RwLock;
use tracing::{info, warn};

/// Per-node enrollment state, surfaced in the UI.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum KeyStatus {
    /// Master key present in authorized_keys - full NOC access.
    Enrolled,
    /// Reachable, but the master key is not installed yet.
    /// UI label: "belum di setup agar full akses".
    NotSetup,
    /// Could not reach the node to check.
    Offline,
    /// Local Windows host - not applicable.
    Skipped,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct KeyStatusItem {
    pub node_id: i64,
    pub hostname: String,
    pub display_name: String,
    pub ssh_host: String,
    pub ssh_user: String,
    pub status: KeyStatus,
    /// Human readable, shown as-is in the UI.
    pub label: String,
    pub detail: String,
    /// True when the node can be provisioned with one click.
    pub can_setup: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EnrollPreview {
    pub node_id: i64,
    pub hostname: String,
    pub public_key_line: String,
    /// Exact commands that would run, each with its safeguard verdict.
    pub steps: Vec<PreviewStep>,
    pub backup_path: String,
    pub all_allowed: bool,
    pub revoke_hint: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PreviewStep {
    pub command: String,
    pub allowed: bool,
    pub reason: Option<String>,
    pub description: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct EnrollResult {
    pub node_id: i64,
    pub hostname: String,
    pub outcome: String, // ENROLLED | ALREADY_PRESENT | BLOCKED | FAILED | SKIPPED
    pub detail: String,
    pub lines_before: Option<u32>,
    pub lines_after: Option<u32>,
    pub backup_path: Option<String>,
    /// Set when the plain path failed and AI assistance is available.
    pub ai_assist_available: bool,
}

#[derive(Debug, Deserialize)]
pub struct EnrollRequest {
    #[serde(default)]
    pub confirm_1: bool,
    #[serde(default)]
    pub confirm_2: bool,
    #[serde(default)]
    pub ack_text: String,
    /// When false (default) only the preview is produced, nothing is executed.
    #[serde(default)]
    pub apply: bool,
}

pub const ACK_PHRASE: &str = "SAYA TAHU RISIKO";

#[derive(Clone)]
pub struct NocKeyState {
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
}

impl NocKeyState {
    pub fn new(nodes: Arc<RwLock<Vec<NodeInfo>>>) -> Self {
        Self { nodes }
    }
}

/// Path to the NOC master private key, from `.env`.
pub fn key_path() -> Option<String> {
    let p = std::env::var("NOC_SSH_KEY_PATH").ok()?;
    if p.trim().is_empty() {
        return None;
    }
    Some(p)
}

pub fn key_comment() -> String {
    std::env::var("NOC_SSH_KEY_COMMENT").unwrap_or_else(|_| safeguard::NOC_KEY_MARKER.to_string())
}

/// Read the public key line from `<NOC_SSH_KEY_PATH>.pub`.
pub fn public_key_line() -> Result<String, String> {
    let priv_path = key_path().ok_or_else(|| "NOC_SSH_KEY_PATH is not set in .env".to_string())?;
    let pub_path = format!("{}.pub", priv_path);
    let raw = std::fs::read_to_string(&pub_path)
        .map_err(|e| format!("Cannot read {}: {}. Generate it with: ssh-keygen -t ed25519 -C \"{}\" -f \"{}\" -N \"\"", pub_path, e, key_comment(), priv_path))?;
    let line = raw.trim().to_string();
    if !line.starts_with("ssh-ed25519 ") {
        return Err(format!("{} is not an ed25519 public key", pub_path));
    }
    if !line.contains(safeguard::NOC_KEY_MARKER) {
        return Err(format!(
            "Public key comment must contain '{}' (regenerate with -C \"{}\")",
            safeguard::NOC_KEY_MARKER,
            key_comment()
        ));
    }
    Ok(line)
}

fn is_local_windows(node: &NodeInfo) -> bool {
    node.id == 2 || node.hostname.eq_ignore_ascii_case("hanz")
}

/// Read-only probe: is the master key already installed on this node?
async fn probe_node(node: &NodeInfo) -> KeyStatusItem {
    let base = KeyStatusItem {
        node_id: node.id,
        hostname: node.hostname.clone(),
        display_name: node.display_name.clone(),
        ssh_host: node.ssh_host.clone(),
        ssh_user: node.ssh_user.clone(),
        status: KeyStatus::Offline,
        label: String::new(),
        detail: String::new(),
        can_setup: false,
    };

    if is_local_windows(node) {
        return KeyStatusItem {
            status: KeyStatus::Skipped,
            label: "Local host - tidak perlu key".to_string(),
            detail: "This is the NOC host itself.".to_string(),
            can_setup: false,
            ..base
        };
    }

    let marker = safeguard::NOC_KEY_MARKER;
    let cmd = format!(
        "grep -cF \"{}\" \"$HOME/.ssh/authorized_keys\" 2>/dev/null || echo 0",
        marker
    );

    match SshSession::exec(node, &cmd).await {
        Ok(out) => {
            let count: u32 = out.trim().lines().last().unwrap_or("0").trim().parse().unwrap_or(0);
            if count > 0 {
                KeyStatusItem {
                    status: KeyStatus::Enrolled,
                    label: "Full akses NOC aktif".to_string(),
                    detail: format!("Master key terpasang ({} entri).", count),
                    can_setup: false,
                    ..base
                }
            } else {
                KeyStatusItem {
                    status: KeyStatus::NotSetup,
                    label: "Belum di setup agar full akses".to_string(),
                    detail: "Klik untuk memasang master key NOC (append-only, akses lama tetap jalan).".to_string(),
                    can_setup: true,
                    ..base
                }
            }
        }
        Err(e) => KeyStatusItem {
            status: KeyStatus::Offline,
            label: "Tidak terjangkau".to_string(),
            detail: format!("{}", e),
            can_setup: false,
            ..base
        },
    }
}

/// Build the exact enrollment steps for a node. Pure - runs nothing.
pub fn build_steps(pub_line: &str, backup_path: &str) -> Vec<PreviewStep> {
    let marker = safeguard::NOC_KEY_MARKER;
    let raw = vec![
        (
            "mkdir -p \"$HOME/.ssh\"".to_string(),
            "Ensure ~/.ssh exists".to_string(),
        ),
        (
            "chmod 700 \"$HOME/.ssh\"".to_string(),
            "Tighten ~/.ssh permissions to 700".to_string(),
        ),
        (
            "touch \"$HOME/.ssh/authorized_keys\"".to_string(),
            "Ensure authorized_keys exists".to_string(),
        ),
        (
            "chmod 600 \"$HOME/.ssh/authorized_keys\"".to_string(),
            "Tighten authorized_keys permissions to 600".to_string(),
        ),
        (
            format!("mkdir -p \"{}\"", backup_path),
            "Create timestamped backup directory".to_string(),
        ),
        (
            format!(
                "cp \"$HOME/.ssh/authorized_keys\" \"{}/authorized_keys\"",
                backup_path
            ),
            "Back up authorized_keys before touching it".to_string(),
        ),
        (
            "wc -l \"$HOME/.ssh/authorized_keys\"".to_string(),
            "Record line count before append (audit evidence)".to_string(),
        ),
        (
            format!(
                "printf '%s\\n' \"{}\" >> \"$HOME/.ssh/authorized_keys\"",
                pub_line
            ),
            "Append the NOC master public key (append-only, never overwrites)".to_string(),
        ),
        (
            format!(
                "grep -cF \"{}\" \"$HOME/.ssh/authorized_keys\"",
                marker
            ),
            "Verify the key is present".to_string(),
        ),
        (
            "wc -l \"$HOME/.ssh/authorized_keys\"".to_string(),
            "Record line count after append (must be +1)".to_string(),
        ),
    ];

    raw.into_iter()
        .map(|(command, description)| {
            let v = safeguard::classify(&command);
            PreviewStep {
                allowed: v.is_allowed(),
                reason: v.reason().map(|s| s.to_string()),
                command,
                description,
            }
        })
        .collect()
}

fn backup_dir() -> String {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    format!("$HOME/.noc-backup/{}", ts)
}

/// GET /api/noc-key/status - probe every node in parallel.
pub async fn status_handler(State(state): State<NocKeyState>) -> impl IntoResponse {
    let nodes = state.nodes.read().await.clone();

    let pub_line_result = public_key_line();
    let key_ready = pub_line_result.is_ok();
    let key_error = pub_line_result.as_ref().err().cloned();

    let mut handles = Vec::new();
    for node in nodes {
        handles.push(tokio::spawn(async move { probe_node(&node).await }));
    }

    let mut items = Vec::new();
    for h in handles {
        if let Ok(item) = h.await {
            items.push(item);
        }
    }
    items.sort_by_key(|i| i.node_id);

    let enrolled = items.iter().filter(|i| i.status == KeyStatus::Enrolled).count();
    let not_setup = items.iter().filter(|i| i.status == KeyStatus::NotSetup).count();
    let offline = items.iter().filter(|i| i.status == KeyStatus::Offline).count();

    axum::Json(serde_json::json!({
        "key_ready": key_ready,
        "key_error": key_error,
        "key_comment": key_comment(),
        "public_key_line": pub_line_result.ok(),
        "enrolled": enrolled,
        "not_setup": not_setup,
        "offline": offline,
        "items": items,
    }))
    .into_response()
}

/// POST /api/nodes/:id/noc-key
/// Without `apply: true` -> dry-run preview only, nothing executes.
/// With `apply: true` -> requires confirm_1 + confirm_2 + ack_text.
pub async fn enroll_handler(
    Path(id): Path<i64>,
    State(state): State<NocKeyState>,
    axum::Json(req): axum::Json<EnrollRequest>,
) -> impl IntoResponse {
    let node = {
        let nodes = state.nodes.read().await;
        nodes.iter().find(|n| n.id == id).cloned()
    };
    let Some(node) = node else {
        return (StatusCode::NOT_FOUND, format!("Node {} not found", id)).into_response();
    };

    if is_local_windows(&node) {
        return axum::Json(EnrollResult {
            node_id: node.id,
            hostname: node.hostname.clone(),
            outcome: "SKIPPED".to_string(),
            detail: "Local Windows host - the NOC runs here, no key needed.".to_string(),
            lines_before: None,
            lines_after: None,
            backup_path: None,
            ai_assist_available: false,
        })
        .into_response();
    }

    let pub_line = match public_key_line() {
        Ok(l) => l,
        Err(e) => return (StatusCode::PRECONDITION_FAILED, e).into_response(),
    };

    let backup_path = backup_dir();
    let steps = build_steps(&pub_line, &backup_path);
    let all_allowed = steps.iter().all(|s| s.allowed);

    // ---- Dry-run preview ----
    if !req.apply {
        return axum::Json(EnrollPreview {
            node_id: node.id,
            hostname: node.hostname.clone(),
            public_key_line: pub_line,
            steps,
            backup_path,
            all_allowed,
            revoke_hint: format!(
                "Manual revoke (never automated): grep -v \"{}\" ~/.ssh/authorized_keys > /tmp/ak && mv /tmp/ak ~/.ssh/authorized_keys",
                safeguard::NOC_KEY_MARKER
            ),
        })
        .into_response();
    }

    // ---- Apply: double confirmation required (_SAFEGUARDS.md R1) ----
    if !req.confirm_1 || !req.confirm_2 || req.ack_text.trim() != ACK_PHRASE {
        return (
            StatusCode::FORBIDDEN,
            format!(
                "Refused: writing to a production filesystem requires confirm_1, confirm_2 and ack_text == \"{}\" (_SAFEGUARDS.md R1). Nothing was executed.",
                ACK_PHRASE
            ),
        )
            .into_response();
    }

    if !all_allowed {
        let blocked: Vec<String> = steps
            .iter()
            .filter(|s| !s.allowed)
            .map(|s| format!("{} -> {}", s.command, s.reason.clone().unwrap_or_default()))
            .collect();
        warn!("NOC key enrollment blocked by safeguard: {:?}", blocked);
        return axum::Json(EnrollResult {
            node_id: node.id,
            hostname: node.hostname.clone(),
            outcome: "BLOCKED".to_string(),
            detail: blocked.join(" | "),
            lines_before: None,
            lines_after: None,
            backup_path: Some(backup_path),
            ai_assist_available: false,
        })
        .into_response();
    }

    match apply_enrollment(&node, &pub_line, &backup_path).await {
        Ok(result) => axum::Json(result).into_response(),
        Err(e) => axum::Json(EnrollResult {
            node_id: node.id,
            hostname: node.hostname.clone(),
            outcome: "FAILED".to_string(),
            detail: e,
            lines_before: None,
            lines_after: None,
            backup_path: Some(backup_path),
            ai_assist_available: true,
        })
        .into_response(),
    }
}

/// Execute the enrollment. Every command was already classified as Allow.
/// Idempotent: if the marker is already present, nothing is appended.
async fn apply_enrollment(
    node: &NodeInfo,
    pub_line: &str,
    backup_path: &str,
) -> Result<EnrollResult, String> {
    let marker = safeguard::NOC_KEY_MARKER;

    // Pre-check: already enrolled?
    let pre = SshSession::exec(
        node,
        &format!(
            "grep -cF \"{}\" \"$HOME/.ssh/authorized_keys\" 2>/dev/null || echo 0",
            marker
        ),
    )
    .await
    .map_err(|e| format!("Pre-check failed: {}", e))?;
    let already: u32 = pre.trim().lines().last().unwrap_or("0").trim().parse().unwrap_or(0);
    if already > 0 {
        return Ok(EnrollResult {
            node_id: node.id,
            hostname: node.hostname.clone(),
            outcome: "ALREADY_PRESENT".to_string(),
            detail: "Master key sudah terpasang. Tidak ada perubahan.".to_string(),
            lines_before: None,
            lines_after: None,
            backup_path: None,
            ai_assist_available: false,
        });
    }

    // Count before.
    let before_raw = SshSession::exec(
        node,
        "wc -l < \"$HOME/.ssh/authorized_keys\" 2>/dev/null || echo 0",
    )
    .await
    .map_err(|e| format!("Line count failed: {}", e))?;
    let lines_before: u32 = before_raw.trim().lines().last().unwrap_or("0").trim().parse().unwrap_or(0);

    // The enrollment runs as one atomic chained invocation. Every constituent
    // command was classified individually above; the chained form is
    // re-validated here by the append rule before it leaves the process.
    let chained = format!(
        "mkdir -p \"$HOME/.ssh\" && chmod 700 \"$HOME/.ssh\" && touch \"$HOME/.ssh/authorized_keys\" && chmod 600 \"$HOME/.ssh/authorized_keys\" && mkdir -p \"{bk}\" && cp \"$HOME/.ssh/authorized_keys\" \"{bk}/authorized_keys\" && printf '%s\\n' \"{key}\" >> \"$HOME/.ssh/authorized_keys\" && grep -cF \"{marker}\" \"$HOME/.ssh/authorized_keys\"",
        bk = backup_path,
        key = pub_line,
        marker = marker
    );

    let verdict = safeguard::classify(&chained);
    if !verdict.is_allowed() {
        return Err(format!(
            "Safeguard refused the enrollment command: {}",
            verdict.reason().unwrap_or("unknown")
        ));
    }

    let out = SshSession::exec(node, &chained)
        .await
        .map_err(|e| format!("Enrollment command failed: {}", e))?;

    let count: u32 = out.trim().lines().last().unwrap_or("0").trim().parse().unwrap_or(0);
    if count == 0 {
        return Err(format!(
            "Key not found after append. Raw output: {}",
            out.trim()
        ));
    }

    let after_raw = SshSession::exec(node, "wc -l < \"$HOME/.ssh/authorized_keys\"")
        .await
        .map_err(|e| format!("Post line count failed: {}", e))?;
    let lines_after: u32 = after_raw.trim().lines().last().unwrap_or("0").trim().parse().unwrap_or(0);

    if lines_after != lines_before + 1 {
        warn!(
            "Node {} authorized_keys line count went {} -> {} (expected +1). Backup at {}",
            node.hostname, lines_before, lines_after, backup_path
        );
    }

    info!(
        "NOC master key enrolled on {} ({} -> {} lines)",
        node.hostname, lines_before, lines_after
    );

    Ok(EnrollResult {
        node_id: node.id,
        hostname: node.hostname.clone(),
        outcome: "ENROLLED".to_string(),
        detail: format!(
            "Master key terpasang. Baris {} -> {}. Backup: {}",
            lines_before, lines_after, backup_path
        ),
        lines_before: Some(lines_before),
        lines_after: Some(lines_after),
        backup_path: Some(backup_path.to_string()),
        ai_assist_available: false,
    })
}
