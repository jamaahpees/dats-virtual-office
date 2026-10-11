//! AI-assisted CVE remediation.
//!
//! The AI only ever PROPOSES. Every command it returns is filtered by
//! `safeguard::classify` before the operator can see it as actionable, and
//! nothing executes without `confirm_1 + confirm_2 + ack_text` per
//! `_SAFEGUARDS.md` R1.
//!
//! Pipeline: Plan (AI + safeguard, no writes) -> Preview (read-only probes,
//! backup path, rollback) -> Apply (backup, run, verify, auto-rollback on
//! failure or service regression).

use crate::cve::{CveItem, CveState, SecurityScoreReport};
use crate::inventory::NodeInfo;
use crate::safeguard::{self, Verdict};
use crate::ssh::SshSession;
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::io::Write as _;
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};
use tokio::sync::RwLock;
use tracing::{info, warn};

pub const ACK_PHRASE: &str = "SAYA TAHU RISIKO";
const AUDIT_LOG: &str = "ai_fix_audit.log";

// ---------------------------------------------------------------- config

#[derive(Clone, Debug)]
pub struct AiConfig {
    pub enabled: bool,
    pub base_url: String,
    pub api_key: String,
    pub model: String,
    pub timeout_secs: u64,
}

impl AiConfig {
    pub fn from_env() -> Self {
        let enabled = std::env::var("NOC_AI_ENABLED")
            .map(|v| v.trim().eq_ignore_ascii_case("true"))
            .unwrap_or(false);
        let base_url = std::env::var("NOC_AI_BASE_URL").unwrap_or_default();
        let api_key = std::env::var("NOC_AI_API_KEY").unwrap_or_default();
        let model = std::env::var("NOC_AI_MODEL").unwrap_or_else(|_| "noc-server".to_string());
        let timeout_secs = std::env::var("NOC_AI_TIMEOUT_SECS")
            .ok()
            .and_then(|v| v.parse().ok())
            .unwrap_or(45);
        Self {
            enabled: enabled && !base_url.is_empty() && !api_key.is_empty(),
            base_url: base_url.trim_end_matches('/').to_string(),
            api_key,
            model,
            timeout_secs,
        }
    }
}

#[derive(Clone)]
pub struct AiFixState {
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
    pub cve: CveState,
    pub config: Arc<AiConfig>,
    /// Refused steps are filed here instead of vanishing with the response.
    pub pending: crate::pending::PendingState,
}

impl AiFixState {
    pub fn new(
        nodes: Arc<RwLock<Vec<NodeInfo>>>,
        cve: CveState,
        pending: crate::pending::PendingState,
    ) -> Self {
        Self {
            nodes,
            cve,
            config: Arc::new(AiConfig::from_env()),
            pending,
        }
    }
}

/// File every refused step as a durable pending decision. Idempotent by id, so
/// a refusal that recurs on every plan never duplicates or resets a decision
/// the operator already made. Records only; executes nothing.
async fn record_blocked_step(
    pending: &crate::pending::PendingState,
    node: &NodeInfo,
    report: &SecurityScoreReport,
    step: &VettedStep,
) {
    let Some(reason) = step.blocked_reason.clone() else {
        return;
    };
    let severity = report
        .items
        .iter()
        .find(|i| i.id == step.cve_id)
        .map(|i| i.severity.clone())
        .unwrap_or_else(|| "MEDIUM".to_string());
    let commands: Vec<String> = step.commands.iter().map(|c| c.command.clone()).collect();
    if commands.is_empty() {
        return;
    }
    let decision = crate::pending::build_decision(
        node.id,
        &node.hostname,
        &step.cve_id,
        "ai_fix",
        &step.intent,
        &severity,
        commands,
        reason,
    );
    pending.record(decision).await;
}

// ---------------------------------------------------------------- wire types

/// Raw step shape the model must produce.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AiStep {
    #[serde(default)]
    pub cve_id: String,
    #[serde(default)]
    pub intent: String,
    #[serde(default)]
    pub commands: Vec<String>,
    #[serde(default)]
    pub verify_command: String,
    #[serde(default)]
    pub rollback_commands: Vec<String>,
    #[serde(default = "default_impact")]
    pub service_impact: String, // none | reload | restart
    #[serde(default = "default_risk")]
    pub risk: String, // low | medium | high
}

fn default_impact() -> String {
    "none".to_string()
}
fn default_risk() -> String {
    "medium".to_string()
}

#[derive(Debug, Deserialize)]
struct AiPlanEnvelope {
    #[serde(default)]
    steps: Vec<AiStep>,
}

/// A step after safeguard filtering, as shown to the operator.
#[derive(Debug, Clone, Serialize)]
pub struct VettedStep {
    pub cve_id: String,
    pub intent: String,
    pub service_impact: String,
    pub risk: String,
    pub commands: Vec<VettedCommand>,
    pub verify_command: Option<VettedCommand>,
    pub rollback_commands: Vec<VettedCommand>,
    /// True only when every command in this step passed the safeguard.
    pub executable: bool,
    /// Why the whole step was refused, when it was.
    pub blocked_reason: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct VettedCommand {
    pub command: String,
    pub allowed: bool,
    pub reason: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct AiPlanResponse {
    pub node_id: i64,
    pub hostname: String,
    pub model: String,
    pub selected_cve_ids: Vec<String>,
    pub steps: Vec<VettedStep>,
    pub executable_steps: usize,
    pub blocked_steps: usize,
    pub backup_path: String,
    pub services_watched: Vec<String>,
    pub ack_phrase: String,
    pub safeguard_mode: String,
    pub notice: String,
}

#[derive(Debug, Deserialize)]
pub struct AiPlanRequest {
    /// CVE ids to fix. Empty means "all vulnerable/warning findings".
    #[serde(default)]
    pub cve_ids: Vec<String>,
}

#[derive(Debug, Deserialize)]
pub struct AiApplyRequest {
    #[serde(default)]
    pub confirm_1: bool,
    #[serde(default)]
    pub confirm_2: bool,
    #[serde(default)]
    pub ack_text: String,
    /// The vetted plan returned by /ai-plan. Re-validated here; a client
    /// cannot smuggle commands in by editing it.
    #[serde(default)]
    pub steps: Vec<AiStep>,
    #[serde(default)]
    pub backup_path: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct StepResult {
    pub cve_id: String,
    pub intent: String,
    /// SUCCESS | BLOCKED | FAILED | DEGRADED | SKIPPED
    pub outcome: String,
    pub detail: String,
    pub executed: Vec<String>,
    pub output: String,
    pub rolled_back: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct AiApplyResponse {
    pub node_id: i64,
    pub hostname: String,
    pub results: Vec<StepResult>,
    pub services_before: Vec<String>,
    pub services_after: Vec<String>,
    pub services_lost: Vec<String>,
    pub backup_path: String,
    pub summary: String,
}

// ---------------------------------------------------------------- audit

fn audit(line: &str) {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let entry = format!("[{}] {}\n", ts, line);
    if let Ok(mut f) = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(AUDIT_LOG)
    {
        let _ = f.write_all(entry.as_bytes());
    }
}

fn backup_dir() -> String {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    format!("$HOME/.noc-backup/{}", ts)
}

/// Validate a user-supplied backup path.  Must match `^/[A-Za-z0-9._/-]{1,120}$`
/// (no shell metacharacters, no newlines, reasonable length).  Falls back to
/// `backup_dir()` when the input is dirty.
fn sanitize_backup_path(raw: &str) -> String {
    let trimmed = raw.trim();
    if trimmed.len() > 120 || trimmed.is_empty() {
        return backup_dir();
    }
    // Only allow absolute paths with safe characters
    let safe = trimmed.starts_with('/')
        && trimmed
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'/' || b == b'.' || b == b'_' || b == b'-');
    if safe {
        trimmed.to_string()
    } else {
        audit(&format!(
            "BACKUP_PATH_REJECTED raw={:?} reason=invalid_chars_or_relative",
            &trimmed[..trimmed.len().min(80)]
        ));
        backup_dir()
    }
}

fn is_local_windows(node: &NodeInfo) -> bool {
    node.id == 2 || node.hostname.eq_ignore_ascii_case("hanz")
}

// ---------------------------------------------------------------- AI call

const SYSTEM_PROMPT: &str = r#"You are a Linux security remediation planner for a NOC. You propose fixes; a human operator executes them.

Return ONLY a JSON object of this exact shape:
{"steps":[{"cve_id":"","intent":"","commands":[""],"verify_command":"","rollback_commands":[""],"service_impact":"none|reload|restart","risk":"low|medium|high"}]}

ABSOLUTE PROHIBITIONS. A plan containing any of these is rejected outright:
- cloudflared, ZeroTier, Tailscale / tailscaled (daemon, state, routes)
- iptables, ip6tables, nftables, ufw, firewalld, firewall-cmd, port forwarding
- DNS records, /etc/resolv.conf, /etc/hosts, bind9/named
- SSL/TLS certificates: certbot, letsencrypt, acme.sh, openssl req/x509/genrsa
- reverse proxies: nginx, caddy, traefik, haproxy, apache2
- network interfaces or routing: ip route, ip addr, ifconfig, netplan, sysctl -w
- anything that stops, restarts, disables or masks a running service or container
- rm -rf, dd, mkfs, shutdown, reboot, kill -9, killall, pkill, chmod 777
- package removal (apt-get remove/purge/autoremove), dist-upgrade, do-release-upgrade
- shell escapes: backticks, $(...), pipe-to-shell, eval, base64 -d, heredocs, sudo su

RULES:
- One command per array element. No chaining with && || ; or pipes.
- Prefer: apt-get update, then apt-get install --only-upgrade -y <package>
- For sshd hardening use sed -i on /etc/ssh/sshd_config touching ONLY PermitRootLogin or PasswordAuthentication, then sshd -t to validate. Never restart sshd; at most systemctl reload sshd.
- Every step needs a verify_command (read-only) and rollback_commands.
- Set service_impact honestly. Steps marked restart, or risk high, are discarded.
- Running applications must not be disturbed. If a fix cannot be done safely online, return it with risk "high" so it is dropped rather than inventing a workaround.
- No prose, no markdown fences. JSON only."#;

async fn call_ai(
    config: &AiConfig,
    report: &SecurityScoreReport,
    selected: &[CveItem],
    os_hint: &str,
) -> Result<Vec<AiStep>, String> {
    let findings: Vec<serde_json::Value> = selected
        .iter()
        .map(|i| {
            serde_json::json!({
                "id": i.id,
                "title": i.title,
                "severity": i.severity,
                "component": i.component,
                "installed_version": i.installed_version,
                "fixed_version": i.fixed_version,
                "description": i.description,
                "suggested_remediation": i.remediation,
            })
        })
        .collect();

    let user_content = serde_json::json!({
        "hostname": report.hostname,
        "os": os_hint,
        "score_pct": report.score_pct,
        "grade": report.grade,
        "pending_security_updates": report.pending_security_updates,
        "reboot_required": report.reboot_required,
        "ssh_root_allowed": report.ssh_root_allowed,
        "ssh_password_allowed": report.ssh_password_allowed,
        "findings_to_fix": findings,
    })
    .to_string();

    let body = serde_json::json!({
        "model": config.model,
        "temperature": 0,
        // Explicit: this gateway streams SSE unless told not to, and an SSE body
        // fails JSON parsing with "expected value at line 1 column 1".
        "stream": false,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content}
        ]
    });

    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(config.timeout_secs))
        .build()
        .map_err(|e| format!("HTTP client error: {}", e))?;

    let url = format!("{}/chat/completions", config.base_url);
    let resp = client
        .post(&url)
        .bearer_auth(&config.api_key)
        .json(&body)
        .send()
        .await
        .map_err(|e| format!("AI request failed: {}", e))?;

    let status = resp.status();
    let text = resp
        .text()
        .await
        .map_err(|e| format!("AI response read failed: {}", e))?;

    if !status.is_success() {
        return Err(format!(
            "AI endpoint returned {}: {}",
            status,
            text.chars().take(300).collect::<String>()
        ));
    }

    let parsed: serde_json::Value =
        serde_json::from_str(&text).map_err(|e| format!("AI response is not JSON: {}", e))?;

    let content = parsed["choices"][0]["message"]["content"]
        .as_str()
        .ok_or_else(|| "AI response has no choices[0].message.content".to_string())?;

    // Tolerate a fenced block, but nothing else.
    let cleaned = content
        .trim()
        .trim_start_matches("```json")
        .trim_start_matches("```")
        .trim_end_matches("```")
        .trim();

    let envelope: AiPlanEnvelope = serde_json::from_str(cleaned)
        .map_err(|e| format!("AI plan does not match the required schema: {}", e))?;

    Ok(envelope.steps)
}

// ---------------------------------------------------------------- vetting

fn vet_command(cmd: &str, extra_packages: &[String]) -> VettedCommand {
    let v = safeguard::classify_with_packages(cmd, extra_packages);
    VettedCommand {
        command: cmd.to_string(),
        allowed: v.is_allowed(),
        reason: v.reason().map(|s| s.to_string()),
    }
}

pub fn vet_steps(steps: Vec<AiStep>, extra_packages: &[String]) -> Vec<VettedStep> {
    steps
        .into_iter()
        .map(|s| {
            let mut blocked_reason = None;

            if s.service_impact.eq_ignore_ascii_case("restart") {
                blocked_reason = Some(
                    "Step declares service_impact=restart; restarting a running service is not permitted".to_string(),
                );
            } else if s.risk.eq_ignore_ascii_case("high") {
                blocked_reason =
                    Some("Step declares risk=high and was dropped automatically".to_string());
            } else if s.commands.is_empty() {
                blocked_reason = Some("Step contains no commands".to_string());
            }

            let commands: Vec<VettedCommand> = s
                .commands
                .iter()
                .map(|c| vet_command(c, extra_packages))
                .collect();

            let verify_command = if s.verify_command.trim().is_empty() {
                None
            } else {
                Some(vet_command(&s.verify_command, extra_packages))
            };

            let rollback_commands: Vec<VettedCommand> = s
                .rollback_commands
                .iter()
                .map(|c| vet_command(c, extra_packages))
                .collect();

            if blocked_reason.is_none() {
                if let Some(bad) = commands.iter().find(|c| !c.allowed) {
                    blocked_reason = Some(format!(
                        "Safeguard refused '{}': {}",
                        bad.command,
                        bad.reason.clone().unwrap_or_default()
                    ));
                }
            }
            if blocked_reason.is_none() {
                if let Some(v) = &verify_command {
                    if !v.allowed {
                        blocked_reason = Some(format!(
                            "Safeguard refused verify command '{}': {}",
                            v.command,
                            v.reason.clone().unwrap_or_default()
                        ));
                    }
                }
            }

            let executable = blocked_reason.is_none();

            VettedStep {
                cve_id: s.cve_id,
                intent: s.intent,
                service_impact: s.service_impact,
                risk: s.risk,
                commands,
                verify_command,
                rollback_commands,
                executable,
                blocked_reason,
            }
        })
        .collect()
}

/// Package names the scanner itself flagged - permitted in addition to the
/// static allow-list in `safeguard`.
fn scanner_packages(report: &SecurityScoreReport) -> Vec<String> {
    report
        .items
        .iter()
        .filter(|i| i.status != "SAFE")
        .map(|i| i.component.trim().to_lowercase())
        .filter(|c| !c.is_empty())
        .collect()
}

// ---------------------------------------------------------------- services

/// Snapshot of currently-running systemd units. Read-only.
async fn snapshot_services(node: &NodeInfo) -> Vec<String> {
    let cmd = "systemctl list-units --type=service --state=running --no-legend --no-pager";
    match SshSession::exec(node, cmd).await {
        Ok(out) => out
            .lines()
            .filter_map(|l| l.split_whitespace().next())
            .filter(|s| s.ends_with(".service"))
            .map(|s| s.to_string())
            .collect(),
        Err(_) => Vec::new(),
    }
}

// ---------------------------------------------------------------- handlers

fn ai_disabled_response() -> axum::response::Response {
    (
        StatusCode::SERVICE_UNAVAILABLE,
        "AI remediation is disabled. Set NOC_AI_ENABLED=true, NOC_AI_BASE_URL and NOC_AI_API_KEY in noc-rust/.env.",
    )
        .into_response()
}

/// POST /api/nodes/:id/cve/ai-plan - dry run. Executes nothing on the node
/// beyond read-only probes.
pub async fn ai_plan_handler(
    Path(id): Path<i64>,
    State(state): State<AiFixState>,
    axum::Json(req): axum::Json<AiPlanRequest>,
) -> impl IntoResponse {
    if !state.config.enabled {
        return ai_disabled_response();
    }

    let node = {
        let nodes = state.nodes.read().await;
        nodes.iter().find(|n| n.id == id).cloned()
    };
    let Some(node) = node else {
        return (StatusCode::NOT_FOUND, format!("Node {} not found", id)).into_response();
    };

    if is_local_windows(&node) {
        return (
            StatusCode::BAD_REQUEST,
            "AI remediation is not available for the local Windows host.",
        )
            .into_response();
    }

    let report = {
        let cache = state.cve.cache.read().await;
        cache.get(&id).cloned()
    };
    let report = match report {
        Some(r) => r,
        None => match crate::cve::run_agentless_cve_scan(id, &state.cve).await {
            Ok(r) => r,
            Err(e) => {
                return (
                    StatusCode::INTERNAL_SERVER_ERROR,
                    format!("CVE scan required before planning: {}", e),
                )
                    .into_response()
            }
        },
    };

    // Selection: explicit ids, or every non-SAFE finding ("sekaligus").
    let selected: Vec<CveItem> = if req.cve_ids.is_empty() {
        report
            .items
            .iter()
            .filter(|i| i.status != "SAFE")
            .cloned()
            .collect()
    } else {
        report
            .items
            .iter()
            .filter(|i| req.cve_ids.iter().any(|w| w == &i.id))
            .cloned()
            .collect()
    };

    if selected.is_empty() {
        return (
            StatusCode::BAD_REQUEST,
            "No matching findings to remediate.",
        )
            .into_response();
    }

    let os_hint = SshSession::exec(&node, "uname -srm")
        .await
        .unwrap_or_else(|_| "Linux".to_string())
        .trim()
        .to_string();

    let raw_steps = match call_ai(&state.config, &report, &selected, &os_hint).await {
        Ok(s) => s,
        Err(e) => {
            audit(&format!("PLAN_FAILED node={} err={}", node.hostname, e));
            return (StatusCode::BAD_GATEWAY, e).into_response();
        }
    };

    let extra = scanner_packages(&report);
    let steps = vet_steps(raw_steps, &extra);

    for s in &steps {
        for c in &s.commands {
            audit(&format!(
                "PLAN node={} cve={} verdict={} cmd={}",
                node.hostname,
                s.cve_id,
                if c.allowed { "ALLOW" } else { "BLOCK" },
                c.command
            ));
        }
        if let Some(r) = &s.blocked_reason {
            audit(&format!(
                "PLAN_STEP_BLOCKED node={} cve={} reason={}",
                node.hostname, s.cve_id, r
            ));
            record_blocked_step(&state.pending, &node, &report, s).await;
        }
    }

    let executable_steps = steps.iter().filter(|s| s.executable).count();
    let blocked_steps = steps.len() - executable_steps;
    let services_watched = snapshot_services(&node).await;

    axum::Json(AiPlanResponse {
        node_id: node.id,
        hostname: node.hostname.clone(),
        model: state.config.model.clone(),
        selected_cve_ids: selected.iter().map(|i| i.id.clone()).collect(),
        steps,
        executable_steps,
        blocked_steps,
        backup_path: backup_dir(),
        services_watched,
        ack_phrase: ACK_PHRASE.to_string(),
        safeguard_mode: "STRICT".to_string(),
        notice: "Dry run only. Nothing has been executed on the node.".to_string(),
    })
    .into_response()
}

/// POST /api/nodes/:id/cve/ai-apply - guarded execution.
pub async fn ai_apply_handler(
    Path(id): Path<i64>,
    State(state): State<AiFixState>,
    axum::Json(req): axum::Json<AiApplyRequest>,
) -> impl IntoResponse {
    if !state.config.enabled {
        return ai_disabled_response();
    }

    // Gate first: refuse before looking at anything else.
    if !req.confirm_1 || !req.confirm_2 || req.ack_text.trim() != ACK_PHRASE {
        audit(&format!("APPLY_REFUSED node_id={} reason=missing_confirmation", id));
        return (
            StatusCode::FORBIDDEN,
            format!(
                "Refused: touching a production node requires confirm_1, confirm_2 and ack_text == \"{}\" (_SAFEGUARDS.md R1). Nothing was executed.",
                ACK_PHRASE
            ),
        )
            .into_response();
    }

    let node = {
        let nodes = state.nodes.read().await;
        nodes.iter().find(|n| n.id == id).cloned()
    };
    let Some(node) = node else {
        return (StatusCode::NOT_FOUND, format!("Node {} not found", id)).into_response();
    };

    if is_local_windows(&node) {
        return (
            StatusCode::BAD_REQUEST,
            "AI remediation is not available for the local Windows host.",
        )
            .into_response();
    }

    let cached_report = {
        let cache = state.cve.cache.read().await;
        cache.get(&id).cloned()
    };
    let extra = cached_report
        .as_ref()
        .map(scanner_packages)
        .unwrap_or_default();

    // Re-vet server side. The client's plan is untrusted input.
    let steps = vet_steps(req.steps, &extra);
    if steps.is_empty() {
        return (StatusCode::BAD_REQUEST, "No steps submitted.").into_response();
    }

    let backup_path = if req.backup_path.trim().is_empty() {
        backup_dir()
    } else {
        sanitize_backup_path(&req.backup_path)
    };

    let services_before = snapshot_services(&node).await;
    audit(&format!(
        "APPLY_START node={} steps={} services_running={}",
        node.hostname,
        steps.len(),
        services_before.len()
    ));

    // Backup directory up front. Config edits back up their own file.
    // Classify the constructed command — backup_path is caller-supplied and must
    // not bypass safeguard (§7.6 injection fix).
    let mkdir_cmd = format!("mkdir -p \"{}\"", backup_path);
    match safeguard::classify(&mkdir_cmd) {
        Verdict::Allow => {
            let _ = SshSession::exec(&node, &mkdir_cmd).await;
        }
        Verdict::Block(r) => {
            audit(&format!(
                "APPLY_BACKUP_BLOCKED node={} path={} reason={}",
                node.hostname, backup_path, r
            ));
            // Fall through — individual file backups may still work with
            // the default path if the commands use $HOME/.noc-backup.
        }
    }

    let mut results = Vec::new();

    for step in &steps {
        if !step.executable {
            let reason = step
                .blocked_reason
                .clone()
                .unwrap_or_else(|| "Refused by safeguard".to_string());
            audit(&format!(
                "APPLY_BLOCKED node={} cve={} reason={}",
                node.hostname, step.cve_id, reason
            ));
            // The refusal outlives this response: file it as a decision.
            if let Some(rep) = &cached_report {
                record_blocked_step(&state.pending, &node, rep, step).await;
            }
            results.push(StepResult {
                cve_id: step.cve_id.clone(),
                intent: step.intent.clone(),
                outcome: "BLOCKED".to_string(),
                detail: reason,
                executed: Vec::new(),
                output: String::new(),
                rolled_back: false,
            });
            continue;
        }

        // Back up sshd_config before any config edit.
        if step
            .commands
            .iter()
            .any(|c| c.command.contains("/etc/ssh/sshd_config"))
        {
            let bk = format!(
                "cp /etc/ssh/sshd_config \"{}/sshd_config\"",
                backup_path
            );
            if safeguard::classify(&bk).is_allowed() {
                let _ = SshSession::exec(&node, &bk).await;
            }
        }

        let mut executed = Vec::new();
        let mut output = String::new();
        let mut failed: Option<String> = None;

        for c in &step.commands {
            // Third and final check, immediately before the wire.
            match safeguard::classify_with_packages(&c.command, &extra) {
                Verdict::Allow => {}
                Verdict::Block(r) => {
                    failed = Some(format!("Safeguard refused at execution time: {}", r));
                    break;
                }
            }
            audit(&format!(
                "APPLY_EXEC node={} cve={} cmd={}",
                node.hostname, step.cve_id, c.command
            ));
            match SshSession::exec(&node, &c.command).await {
                Ok(out) => {
                    executed.push(c.command.clone());
                    output.push_str(&format!("$ {}\n{}\n", c.command, out.trim()));
                    audit(&format!(
                        "APPLY_OK node={} cve={} out_len={}",
                        node.hostname,
                        step.cve_id,
                        out.len()
                    ));
                }
                Err(e) => {
                    failed = Some(format!("'{}' failed: {}", c.command, e));
                    audit(&format!(
                        "APPLY_FAIL node={} cve={} cmd={} err={}",
                        node.hostname, step.cve_id, c.command, e
                    ));
                    break;
                }
            }
        }

        // Verify.
        if failed.is_none() {
            if let Some(v) = &step.verify_command {
                if v.allowed {
                    match SshSession::exec(&node, &v.command).await {
                        Ok(out) => {
                            output.push_str(&format!("$ {}\n{}\n", v.command, out.trim()));
                        }
                        Err(e) => {
                            failed = Some(format!("Verification failed: {}", e));
                        }
                    }
                }
            }
        }

        // Service-continuity guard.
        let mut degraded = Vec::new();
        if failed.is_none() {
            let after = snapshot_services(&node).await;
            degraded = services_before
                .iter()
                .filter(|s| !after.contains(s))
                .cloned()
                .collect::<Vec<_>>();
        }

        let needs_rollback = failed.is_some() || !degraded.is_empty();
        let mut rolled_back = false;

        if needs_rollback && !step.rollback_commands.is_empty() {
            for rb in &step.rollback_commands {
                if !rb.allowed {
                    continue;
                }
                if safeguard::classify_with_packages(&rb.command, &extra).is_allowed() {
                    audit(&format!(
                        "ROLLBACK node={} cve={} cmd={}",
                        node.hostname, step.cve_id, rb.command
                    ));
                    if let Ok(out) = SshSession::exec(&node, &rb.command).await {
                        output.push_str(&format!("[rollback] $ {}\n{}\n", rb.command, out.trim()));
                        rolled_back = true;
                    }
                }
            }
        }

        let (outcome, detail) = if !degraded.is_empty() {
            (
                "DEGRADED".to_string(),
                format!(
                    "Service(s) stopped running after this step: {}. Rollback {}. Backup: {}",
                    degraded.join(", "),
                    if rolled_back { "applied" } else { "unavailable - manual review needed" },
                    backup_path
                ),
            )
        } else if let Some(e) = failed {
            (
                "FAILED".to_string(),
                format!(
                    "{}. Rollback {}. Backup: {}",
                    e,
                    if rolled_back { "applied" } else { "unavailable" },
                    backup_path
                ),
            )
        } else {
            ("SUCCESS".to_string(), step.intent.clone())
        };

        results.push(StepResult {
            cve_id: step.cve_id.clone(),
            intent: step.intent.clone(),
            outcome,
            detail,
            executed,
            output,
            rolled_back,
        });
    }

    let services_after = snapshot_services(&node).await;
    let services_lost: Vec<String> = services_before
        .iter()
        .filter(|s| !services_after.contains(s))
        .cloned()
        .collect();

    if !services_lost.is_empty() {
        warn!(
            "Node {}: services no longer running after AI fix: {:?}",
            node.hostname, services_lost
        );
    }

    // Invalidate the CVE cache so the next read rescans and the score updates.
    {
        let mut cache = state.cve.cache.write().await;
        cache.remove(&id);
    }

    let ok = results.iter().filter(|r| r.outcome == "SUCCESS").count();
    let blocked = results.iter().filter(|r| r.outcome == "BLOCKED").count();
    let bad = results.len() - ok - blocked;

    let summary = format!(
        "{} berhasil, {} diblokir safeguard, {} gagal/degraded. {} layanan berjalan sebelum, {} sesudah.",
        ok,
        blocked,
        bad,
        services_before.len(),
        services_after.len()
    );

    audit(&format!(
        "APPLY_DONE node={} ok={} blocked={} bad={} services_lost={:?}",
        node.hostname, ok, blocked, bad, services_lost
    ));
    info!("AI fix complete on {}: {}", node.hostname, summary);

    axum::Json(AiApplyResponse {
        node_id: node.id,
        hostname: node.hostname.clone(),
        results,
        services_before,
        services_after,
        services_lost,
        backup_path,
        summary,
    })
    .into_response()
}

/// GET /api/ai/status - lets the UI hide AI controls when disabled.
pub async fn ai_status_handler(State(state): State<AiFixState>) -> impl IntoResponse {
    axum::Json(serde_json::json!({
        "enabled": state.config.enabled,
        "model": state.config.model,
        "base_url": state.config.base_url,
        "safeguard_mode": "STRICT",
        "ack_phrase": ACK_PHRASE,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn step(cmds: &[&str], impact: &str, risk: &str) -> AiStep {
        AiStep {
            cve_id: "TEST-1".to_string(),
            intent: "test".to_string(),
            commands: cmds.iter().map(|s| s.to_string()).collect(),
            verify_command: "uname -r".to_string(),
            rollback_commands: vec![],
            service_impact: impact.to_string(),
            risk: risk.to_string(),
        }
    }

    #[test]
    fn drops_restart_and_high_risk_steps() {
        let v = vet_steps(
            vec![
                step(&["apt-get update"], "restart", "low"),
                step(&["apt-get update"], "none", "high"),
            ],
            &[],
        );
        assert!(!v[0].executable);
        assert!(!v[1].executable);
    }

    #[test]
    fn blocks_step_with_forbidden_command() {
        let v = vet_steps(vec![step(&["ufw allow 22"], "none", "low")], &[]);
        assert!(!v[0].executable);
        assert!(v[0].blocked_reason.is_some());
    }

    #[test]
    fn allows_clean_package_upgrade() {
        let v = vet_steps(
            vec![step(
                &["apt-get install --only-upgrade -y openssh-server"],
                "none",
                "low",
            )],
            &[],
        );
        assert!(v[0].executable, "{:?}", v[0].blocked_reason);
    }

    // §7.6 — backup_path shell-injection mitigation
    #[test]
    fn sanitize_backup_path_rejects_injection() {
        // Classic injection: quote-escape + rm
        let evil = "/tmp/x\"; rm -rf /var; echo \"";
        let result = sanitize_backup_path(evil);
        assert!(
            !result.contains("rm"),
            "injection payload must be rejected, got: {}",
            result
        );
        assert!(
            result.contains(".noc-backup"),
            "should fall back to backup_dir(), got: {}",
            result
        );
    }

    #[test]
    fn sanitize_backup_path_rejects_newline() {
        let evil = "/tmp/ok\n/etc/shadow";
        let result = sanitize_backup_path(evil);
        assert!(result.contains(".noc-backup"));
    }

    #[test]
    fn sanitize_backup_path_rejects_backtick() {
        let evil = "/tmp/`whoami`";
        let result = sanitize_backup_path(evil);
        assert!(result.contains(".noc-backup"));
    }

    #[test]
    fn sanitize_backup_path_rejects_dollar() {
        let evil = "/tmp/$(id)";
        let result = sanitize_backup_path(evil);
        assert!(result.contains(".noc-backup"));
    }

    #[test]
    fn sanitize_backup_path_accepts_clean() {
        assert_eq!(
            sanitize_backup_path("/root/.noc-backup/12345"),
            "/root/.noc-backup/12345"
        );
    }

    #[test]
    fn sanitize_backup_path_rejects_relative() {
        let result = sanitize_backup_path("../etc/passwd");
        assert!(result.contains(".noc-backup"));
    }

    #[test]
    fn sanitize_backup_path_rejects_too_long() {
        let evil = format!("/{}", "a".repeat(200));
        let result = sanitize_backup_path(&evil);
        assert!(result.contains(".noc-backup"));
    }
}
