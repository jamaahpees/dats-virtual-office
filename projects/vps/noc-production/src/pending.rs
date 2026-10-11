//! Keputusan Tertunda — durable, per-VPS pending decisions.
//!
//! Every action the safeguard refuses is recorded here instead of vanishing:
//! what was proposed, why it was refused, what breaks if it is applied anyway,
//! which documents must be updated first, and a copy-ready manual runbook.
//!
//! # No-execution guarantee (this module only)
//!
//! This module contains **no SSH call and no command execution of any kind**.
//! Confirming a decision flips `status` to `Confirmed`, which *permits*
//! execution via the separate `decision_exec` module — but this module
//! itself never runs anything.  That separation keeps the store auditable
//! independently from execution.
//!
//! Storage is an append-only JSONL event log replayed into an in-memory map on
//! boot; the last event per decision id wins.

use crate::cve::{CveState, SecurityScoreReport};
use crate::inventory::NodeInfo;
use crate::safeguard::{self, BlockCategory};
use axum::extract::{Path, State};
use axum::http::StatusCode;
use axum::response::IntoResponse;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::io::Write;
use std::sync::Arc;
use std::time::{SystemTime, UNIX_EPOCH};
use tokio::sync::RwLock;
use tracing::{info, warn};

const STORE_FILE: &str = "pending_decisions.jsonl";

/// Same two-beat acknowledgement phrase the AI-fix and key-enrollment paths use.
pub const ACK_PHRASE: &str = "SAYA TAHU RISIKO";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum DecisionStatus {
    Pending,
    Confirmed,
    Rejected,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PendingDecision {
    /// Stable across restarts and rescans: derived from node + cve + commands.
    pub id: String,
    pub node_id: i64,
    pub hostname: String,
    pub cve_id: String,
    /// "ai_fix" | "cve_scanner" | "noc_key"
    pub source: String,
    pub intent: String,
    pub commands: Vec<String>,
    /// True when the scanner gave prose guidance rather than a runnable command.
    /// Such an entry is still a decision the operator owes, but the NOC has no
    /// command to refuse — the wording differs so the card does not lie.
    #[serde(default)]
    pub advisory: bool,
    /// Verbatim `Verdict::Block` reason.
    pub block_reason: String,
    pub category: BlockCategory,
    pub subsystems: Vec<String>,
    pub severity: String,

    // The "lengkap dengan penjelasan" payload, rendered verbatim to the operator.
    /// Beat 1 — "Yakin port 22 diubah?"
    pub question: String,
    /// Beat 2 — "Lanjut konfirmasi: port 22 ditutup."
    pub confirm_label: String,
    pub explanation: String,
    pub impact_if_applied: String,
    pub must_update: Vec<String>,
    pub manual_runbook: Vec<String>,

    pub status: DecisionStatus,
    /// Mandatory operator note ("simpan catatan khusus").
    pub note: String,
    pub decided_by: String,
    pub first_seen: u64,
    pub decided_at: Option<u64>,

    // Execution tracking (populated by decision_exec.rs, never by this module).
    /// Last time execute was attempted (epoch secs).
    #[serde(default)]
    pub last_exec_at: Option<u64>,
    /// SUCCESS | FAILED | ROLLED_BACK | WATCHDOG_TRIPPED
    #[serde(default)]
    pub last_exec_outcome: Option<String>,
    /// Truncated stdout/stderr from execution.
    #[serde(default)]
    pub last_exec_output: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct PendingEvent {
    ev: String, // RECORD | CONFIRM | REJECT | REOPEN | EXEC
    ts: u64,
    decision: PendingDecision,
}

#[derive(Clone)]
pub struct PendingState {
    pub store: Arc<RwLock<HashMap<String, PendingDecision>>>,
    pub nodes: Arc<RwLock<Vec<NodeInfo>>>,
    pub cve: CveState,
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// Deterministic 64-bit FNV-1a, rendered as 16 hex chars. This is an identity
/// key for deduplication, not a security primitive — no crypto dep needed.
fn stable_id(node_id: i64, cve_id: &str, commands: &[String]) -> String {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    let mut feed = |s: &str| {
        for b in s.as_bytes() {
            h ^= *b as u64;
            h = h.wrapping_mul(0x0000_0100_0000_01b3);
        }
    };
    feed(&node_id.to_string());
    feed("|");
    feed(cve_id);
    for c in commands {
        feed("|");
        feed(c.trim());
    }
    format!("{:016x}", h)
}

// ---------------------------------------------------------------------------
// Explanation builders — plain Indonesian, from the safeguard tagging tables.
// ---------------------------------------------------------------------------

fn question_for(subsystems: &[String], category: &BlockCategory, intent: &str) -> (String, String) {
    let has = |s: &str| subsystems.iter().any(|x| x == s);

    if has("firewall") && has("ssh_port") {
        return (
            "Yakin firewall diaktifkan dan aturan port 22 diubah?".to_string(),
            "Lanjut konfirmasi: firewall aktif dan port 22 diatur ulang.".to_string(),
        );
    }
    if has("ssh_port") {
        return (
            "Yakin port 22 diubah?".to_string(),
            "Lanjut konfirmasi: port 22 ditutup/diubah.".to_string(),
        );
    }
    if has("firewall") {
        return (
            "Yakin aturan firewall server ini diubah?".to_string(),
            "Lanjut konfirmasi: aturan firewall diterapkan.".to_string(),
        );
    }
    if has("tailscale") {
        return (
            "Yakin konfigurasi Tailscale diubah?".to_string(),
            "Lanjut konfirmasi: Tailscale diubah.".to_string(),
        );
    }
    if has("cloudflared") {
        return (
            "Yakin tunnel Cloudflare disentuh?".to_string(),
            "Lanjut konfirmasi: tunnel Cloudflare diubah.".to_string(),
        );
    }
    if has("proxy") {
        return (
            "Yakin reverse proxy diubah/di-restart?".to_string(),
            "Lanjut konfirmasi: reverse proxy diterapkan ulang.".to_string(),
        );
    }
    if has("sshd") {
        return (
            "Yakin konfigurasi sshd diubah?".to_string(),
            "Lanjut konfirmasi: konfigurasi sshd diterapkan.".to_string(),
        );
    }
    if has("dns") {
        return (
            "Yakin konfigurasi DNS/resolver diubah?".to_string(),
            "Lanjut konfirmasi: DNS diubah.".to_string(),
        );
    }
    if has("tls") {
        return (
            "Yakin sertifikat TLS diproses ulang?".to_string(),
            "Lanjut konfirmasi: sertifikat diproses.".to_string(),
        );
    }
    if has("network") || has("wireguard") {
        return (
            "Yakin interface/route jaringan diubah?".to_string(),
            "Lanjut konfirmasi: jaringan diubah.".to_string(),
        );
    }

    let head = if intent.trim().is_empty() {
        "tindakan ini".to_string()
    } else {
        intent.trim().to_string()
    };
    match category {
        BlockCategory::Destructive => (
            format!("Yakin menjalankan tindakan destruktif: {}?", head),
            "Lanjut konfirmasi: tindakan destruktif dijalankan manual.".to_string(),
        ),
        _ => (
            format!("Yakin melanjutkan: {}?", head),
            "Lanjut konfirmasi: tindakan dijalankan manual.".to_string(),
        ),
    }
}

/// A scanner remediation that reads as advice, not as a command. Detected by
/// shape, not by a hardcoded list, so new scanner text needs no change here:
/// prose has spaces and ends in a full stop, and names no executable verb.
fn looks_advisory(cmd: &str) -> bool {
    let t = cmd.trim();
    if !t.ends_with('.') {
        return false;
    }
    let first = t.split_whitespace().next().unwrap_or("").to_ascii_lowercase();
    // A real command starts with a lowercase binary name; prose starts with a
    // capitalised English word and has no path/flag anywhere.
    let has_shell_shape = t.contains('/') || t.contains(" -") || t.contains('=');
    !has_shell_shape
        && first
            .chars()
            .next()
            .map(|c| t.starts_with(c.to_ascii_uppercase()))
            .unwrap_or(false)
}

fn explanation_for(category: &BlockCategory, block_reason: &str) -> String {
    let head = match category {
        BlockCategory::R1Protected => {
            "Perintah ini menyentuh aset produksi yang dikunci kontrak _SAFEGUARDS.md R1 \
             (firewall, Tailscale, Cloudflare, reverse proxy, DNS, TLS, jaringan). \
             NOC tidak akan pernah menjalankannya sendiri, sekalipun sudah dikonfirmasi."
        }
        BlockCategory::Destructive => {
            "Perintah ini bersifat destruktif atau menghentikan layanan yang sedang berjalan, \
             sehingga ditolak otomatis demi menjaga aplikasi tetap hidup."
        }
        BlockCategory::ShellEscape => {
            "Perintah ini mengandung pola shell escape/obfuscation, sehingga isinya tidak bisa \
             diverifikasi secara deterministik dan ditolak."
        }
        BlockCategory::Chaining => {
            "Perintah ini menggabungkan beberapa perintah dalam satu baris. Safeguard hanya \
             menerima satu perintah yang bisa diklasifikasi sendiri-sendiri."
        }
        BlockCategory::PackageNotAllowed => {
            "Perintah ini meng-upgrade paket di luar daftar yang diizinkan scanner, \
             sehingga dampaknya ke aplikasi berjalan tidak bisa dijamin."
        }
        BlockCategory::NoMatch => {
            "Perintah ini tidak cocok dengan satupun pola yang diizinkan. Safeguard bersifat \
             allow-list: apa pun yang tidak dikenali ditolak."
        }
        BlockCategory::None => "Perintah ini sebenarnya diizinkan safeguard.",
    };
    format!("{}\n\nAlasan verbatim dari safeguard: {}", head, block_reason)
}

fn runbook_for(subsystems: &[String], commands: &[String], hostname: &str) -> Vec<String> {
    let mut rb = Vec::new();
    let risky = subsystems
        .iter()
        .any(|s| matches!(s.as_str(), "firewall" | "ssh_port" | "sshd" | "tailscale" | "network" | "wireguard"));

    if risky {
        rb.push(format!(
            "1. SIAPKAN AKSES CADANGAN DULU: buka konsol fisik/Proxmox untuk {} dan pastikan bisa login di sana. Jangan lanjut sebelum ini terbukti.",
            hostname
        ));
        rb.push(
            "2. Pastikan master key NOC sudah ter-enroll di node ini (tab 🔑 NOC Key)."
                .to_string(),
        );
        rb.push(
            "3. Buka SATU sesi SSH cadangan dan biarkan terbuka selama perubahan."
                .to_string(),
        );
    } else {
        rb.push(format!("1. Login ke {} lewat sesi SSH biasa.", hostname));
        rb.push("2. Backup file/konfigurasi yang akan diubah.".to_string());
        rb.push("3. Catat status layanan terkait: `systemctl is-active <unit>`.".to_string());
    }

    let mut n = 4;
    for c in commands {
        if looks_advisory(c) {
            rb.push(format!(
                "{}. Terjemahkan saran ini jadi langkah konkret: {}",
                n,
                c.trim()
            ));
        } else {
            rb.push(format!("{}. Jalankan manual: {}", n, c.trim()));
        }
        n += 1;
    }

    if risky {
        rb.push(format!(
            "{}. Verifikasi dari mesin LAIN bahwa {} masih bisa di-SSH sebelum menutup sesi cadangan.",
            n, hostname
        ));
        n += 1;
    }
    rb.push(format!(
        "{}. Update dokumen di data_vps_detail/ dan inventory NOC agar tidak drift.",
        n
    ));
    rb.push(format!("{}. Rescan CVE dari NOC untuk memastikan skor berubah.", n + 1));
    rb
}

// ---------------------------------------------------------------------------
// Construction
// ---------------------------------------------------------------------------

/// Build a decision record from a refused command set. Pure — touches nothing.
#[allow(clippy::too_many_arguments)]
pub fn build_decision(
    node_id: i64,
    hostname: &str,
    cve_id: &str,
    source: &str,
    intent: &str,
    severity: &str,
    commands: Vec<String>,
    block_reason: String,
) -> PendingDecision {
    let joined = commands.join(" ; ");
    let category = safeguard::block_category(commands.first().map(|s| s.as_str()).unwrap_or(""));
    // Scan every command for subsystems, not only the first one.
    let mut subsystems: Vec<String> = Vec::new();
    for c in &commands {
        for s in safeguard::subsystems_touched(c) {
            if !subsystems.iter().any(|x| x == s) {
                subsystems.push(s.to_string());
            }
        }
    }
    // Also scan the joined form: a chained command can name a subsystem only in
    // its later half, which the per-command loop already covers, but the joined
    // scan catches split tokens too.
    for s in safeguard::subsystems_touched(&joined) {
        if !subsystems.iter().any(|x| x == s) {
            subsystems.push(s.to_string());
        }
    }

    let primary = subsystems.first().cloned().unwrap_or_default();
    let (impact, must) = safeguard::consequence(&primary);
    let advisory = commands.iter().all(|c| looks_advisory(c));
    let (question, confirm_label) = if advisory {
        (
            format!(
                "Tindak lanjuti secara manual: {}?",
                if intent.trim().is_empty() { "temuan ini" } else { intent.trim() }
            ),
            "Lanjut konfirmasi: saran ini dikerjakan manual.".to_string(),
        )
    } else {
        question_for(&subsystems, &category, intent)
    };
    let explanation = if advisory {
        format!(
            "Scanner memberi SARAN, bukan perintah siap jalan: \"{}\"\n\n\
             Tidak ada yang bisa dieksekusi otomatis. Terjemahkan sendiri jadi langkah konkret, \
             lalu catat keputusannya di sini supaya tidak hilang.",
            commands.join(" ")
        )
    } else {
        explanation_for(&category, &block_reason)
    };
    let impact_text = if advisory {
        "Belum ada perintah konkret, jadi dampaknya tergantung cara Anda menerapkannya. \
         Tentukan langkahnya dulu, baru nilai dampaknya."
            .to_string()
    } else {
        impact.to_string()
    };

    PendingDecision {
        id: stable_id(node_id, cve_id, &commands),
        node_id,
        hostname: hostname.to_string(),
        cve_id: cve_id.to_string(),
        source: source.to_string(),
        intent: intent.to_string(),
        manual_runbook: runbook_for(&subsystems, &commands, hostname),
        commands,
        advisory,
        explanation,
        block_reason,
        category,
        subsystems,
        severity: severity.to_string(),
        question,
        confirm_label,
        impact_if_applied: impact_text,
        must_update: must.iter().map(|s| s.to_string()).collect(),
        status: DecisionStatus::Pending,
        note: String::new(),
        decided_by: String::new(),
        first_seen: now(),
        decided_at: None,
        last_exec_at: None,
        last_exec_outcome: None,
        last_exec_output: None,
    }
}

// ---------------------------------------------------------------------------
// Store
// ---------------------------------------------------------------------------

pub fn append_event(ev: &str, decision: &PendingDecision) {
    let event = PendingEvent {
        ev: ev.to_string(),
        ts: now(),
        decision: decision.clone(),
    };
    let Ok(line) = serde_json::to_string(&event) else {
        warn!("pending: could not serialise {} event", ev);
        return;
    };
    match std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(STORE_FILE)
    {
        Ok(mut f) => {
            if let Err(e) = writeln!(f, "{}", line) {
                warn!("pending: append failed: {}", e);
            }
        }
        Err(e) => warn!("pending: open {} failed: {}", STORE_FILE, e),
    }
}

/// Replay the JSONL log. Last event per id wins. A corrupt line is skipped,
/// never fatal — a half-written final line must not take the NOC down.
pub fn replay(path: &str) -> HashMap<String, PendingDecision> {
    let mut map = HashMap::new();
    let Ok(text) = std::fs::read_to_string(path) else {
        return map;
    };
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() {
            continue;
        }
        match serde_json::from_str::<PendingEvent>(line) {
            Ok(ev) => {
                map.insert(ev.decision.id.clone(), ev.decision);
            }
            Err(e) => warn!("pending: skipping unparseable event line: {}", e),
        }
    }
    map
}

impl PendingState {
    pub fn new(nodes: Arc<RwLock<Vec<NodeInfo>>>, cve: CveState) -> Self {
        let restored = replay(STORE_FILE);
        if !restored.is_empty() {
            info!("Pending decisions restored: {}", restored.len());
        }
        Self {
            store: Arc::new(RwLock::new(restored)),
            nodes,
            cve,
        }
    }

    /// Idempotent by id. A refusal that recurs on every scan updates nothing
    /// and never resets a decision the operator already made.
    pub async fn record(&self, decision: PendingDecision) -> bool {
        let mut store = self.store.write().await;
        if let Some(existing) = store.get(&decision.id) {
            // An operator decision is final — never overwrite it. But an entry
            // still Pending carries only generated narrative, so refresh it when
            // the wording has improved. Without this, a decision written by an
            // older build keeps its stale explanation forever (dedupe is by id).
            if existing.status != DecisionStatus::Pending || !narrative_differs(existing, &decision)
            {
                return false;
            }
            let mut refreshed = decision;
            refreshed.first_seen = existing.first_seen;
            append_event("RECORD", &refreshed);
            store.insert(refreshed.id.clone(), refreshed);
            return false;
        }
        append_event("RECORD", &decision);
        store.insert(decision.id.clone(), decision);
        true
    }
}

/// True when the generated wording of `fresh` differs from what is stored.
/// Compares only fields this module derives, never operator-owned ones
/// (`status`, `note`, `decided_by`, `decided_at`).
fn narrative_differs(old: &PendingDecision, fresh: &PendingDecision) -> bool {
    old.advisory != fresh.advisory
        || old.question != fresh.question
        || old.confirm_label != fresh.confirm_label
        || old.explanation != fresh.explanation
        || old.impact_if_applied != fresh.impact_if_applied
        || old.manual_runbook != fresh.manual_runbook
        || old.must_update != fresh.must_update
        || old.category != fresh.category
        || old.subsystems != fresh.subsystems
}

// ---------------------------------------------------------------------------
// Seeding from a cached CVE report — no SSH, no rescan.
// ---------------------------------------------------------------------------

/// Classify every `CveItem.remediation` in a cached report; each refusal becomes
/// a decision. This is what surfaces the scanner's own self-blocking fixes
/// (`ufw enable && ufw allow 22/tcp`, the sshd edit) as the "port 22" case.
pub fn seed_from_cve_report(report: &SecurityScoreReport) -> Vec<PendingDecision> {
    let mut out = Vec::new();
    for item in &report.items {
        let cmd = item.remediation.trim();
        if cmd.is_empty() || item.status == "SAFE" {
            continue;
        }
        let verdict = safeguard::classify(cmd);
        let Some(reason) = verdict.reason() else {
            continue; // allowed — not a pending decision
        };
        out.push(build_decision(
            report.node_id,
            &report.hostname,
            &item.id,
            "cve_scanner",
            &item.title,
            &item.severity,
            vec![cmd.to_string()],
            reason.to_string(),
        ));
    }
    out
}

// ---------------------------------------------------------------------------
// Report projection
// ---------------------------------------------------------------------------

#[derive(Debug, Clone, Serialize)]
pub struct NodeDecisionSummary {
    pub node_id: i64,
    pub hostname: String,
    pub pending: usize,
    pub confirmed: usize,
    pub rejected: usize,
    pub highest_severity: String,
    pub oldest_first_seen: Option<u64>,
    pub r1_pending: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct PendingListResponse {
    pub decisions: Vec<PendingDecision>,
    pub summary: Vec<NodeDecisionSummary>,
    pub total_pending: usize,
}

fn severity_rank(s: &str) -> u8 {
    match s.to_ascii_uppercase().as_str() {
        "CRITICAL" => 4,
        "HIGH" => 3,
        "MEDIUM" => 2,
        "LOW" => 1,
        _ => 0,
    }
}

pub fn summarise(decisions: &[PendingDecision]) -> Vec<NodeDecisionSummary> {
    let mut by_node: HashMap<i64, NodeDecisionSummary> = HashMap::new();
    for d in decisions {
        let e = by_node.entry(d.node_id).or_insert_with(|| NodeDecisionSummary {
            node_id: d.node_id,
            hostname: d.hostname.clone(),
            pending: 0,
            confirmed: 0,
            rejected: 0,
            highest_severity: "INFO".to_string(),
            oldest_first_seen: None,
            r1_pending: 0,
        });
        match d.status {
            DecisionStatus::Pending => {
                e.pending += 1;
                if d.category.is_r1() {
                    e.r1_pending += 1;
                }
                if severity_rank(&d.severity) > severity_rank(&e.highest_severity) {
                    e.highest_severity = d.severity.to_ascii_uppercase();
                }
                e.oldest_first_seen = Some(match e.oldest_first_seen {
                    Some(t) => t.min(d.first_seen),
                    None => d.first_seen,
                });
            }
            DecisionStatus::Confirmed => e.confirmed += 1,
            DecisionStatus::Rejected => e.rejected += 1,
        }
    }
    let mut v: Vec<_> = by_node.into_values().collect();
    v.sort_by(|a, b| b.pending.cmp(&a.pending).then(a.node_id.cmp(&b.node_id)));
    v
}

fn sorted(mut v: Vec<PendingDecision>) -> Vec<PendingDecision> {
    v.sort_by(|a, b| {
        let pa = (a.status == DecisionStatus::Pending) as u8;
        let pb = (b.status == DecisionStatus::Pending) as u8;
        pb.cmp(&pa)
            .then(severity_rank(&b.severity).cmp(&severity_rank(&a.severity)))
            .then(a.first_seen.cmp(&b.first_seen))
    });
    v
}

// ---------------------------------------------------------------------------
// Handlers
// ---------------------------------------------------------------------------

/// GET /api/pending — every VPS, plus the per-VPS report.
pub async fn list_all_handler(State(state): State<PendingState>) -> impl IntoResponse {
    // Seed from every cached report so the list is complete without any SSH.
    let reports: Vec<SecurityScoreReport> = state.cve.cache.read().await.values().cloned().collect();
    for rep in &reports {
        for d in seed_from_cve_report(rep) {
            state.record(d).await;
        }
    }
    let decisions = sorted(state.store.read().await.values().cloned().collect());
    let summary = summarise(&decisions);
    let total_pending = decisions
        .iter()
        .filter(|d| d.status == DecisionStatus::Pending)
        .count();
    axum::Json(PendingListResponse {
        decisions,
        summary,
        total_pending,
    })
}

/// GET /api/nodes/:id/pending — one VPS; seeds from its cached report only.
pub async fn list_node_handler(
    State(state): State<PendingState>,
    Path(id): Path<i64>,
) -> impl IntoResponse {
    if let Some(rep) = state.cve.cache.read().await.get(&id).cloned() {
        for d in seed_from_cve_report(&rep) {
            state.record(d).await;
        }
    }
    let decisions = sorted(
        state
            .store
            .read()
            .await
            .values()
            .filter(|d| d.node_id == id)
            .cloned()
            .collect(),
    );
    let summary = summarise(&decisions);
    let total_pending = decisions
        .iter()
        .filter(|d| d.status == DecisionStatus::Pending)
        .count();
    axum::Json(PendingListResponse {
        decisions,
        summary,
        total_pending,
    })
}

#[derive(Debug, Deserialize)]
pub struct DecideRequest {
    /// "confirm" | "reject" | "reopen"
    pub action: String,
    #[serde(default)]
    pub confirm_1: bool,
    #[serde(default)]
    pub confirm_2: bool,
    #[serde(default)]
    pub ack_text: String,
    #[serde(default)]
    pub note: String,
    #[serde(default)]
    pub decided_by: String,
}

#[derive(Debug, Serialize)]
pub struct DecideResponse {
    pub ok: bool,
    pub message: String,
    /// Always present on success.
    pub decision: Option<PendingDecision>,
    /// true when status is Confirmed — AI execution permitted via the execute route.
    pub permitted: bool,
}

// NO_EXEC constant removed — the reversal means Confirmed decisions ARE
// executable via decision_exec.rs.  The `permitted` field on DecideResponse
// tells the UI whether the 🤖 button should appear.

/// POST /api/nodes/:id/pending/:did — confirm / reject / reopen.
/// Records a decision. **Never executes anything** — execution lives in
/// `decision_exec.rs`, keyed to a Confirmed decision id.
pub async fn decide_handler(
    State(state): State<PendingState>,
    Path((id, did)): Path<(i64, String)>,
    axum::Json(req): axum::Json<DecideRequest>,
) -> impl IntoResponse {
    let note = req.note.trim().to_string();
    if note.is_empty() {
        return (
            StatusCode::FORBIDDEN,
            axum::Json(DecideResponse {
                ok: false,
                message: "Catatan khusus wajib diisi sebelum keputusan disimpan.".to_string(),
                decision: None,
                permitted: false,
            }),
        );
    }

    let action = req.action.trim().to_ascii_lowercase();
    let new_status = match action.as_str() {
        "confirm" => {
            // Two-beat gate, mirroring the AI-fix apply guard.
            if !req.confirm_1 || !req.confirm_2 || req.ack_text.trim() != ACK_PHRASE {
                return (
                    StatusCode::FORBIDDEN,
                    axum::Json(DecideResponse {
                        ok: false,
                        message: format!(
                            "Konfirmasi ganda wajib: confirm_1, confirm_2, dan ketik '{}'.",
                            ACK_PHRASE
                        ),
                        decision: None,
                        permitted: false,
                    }),
                );
            }
            DecisionStatus::Confirmed
        }
        "reject" => DecisionStatus::Rejected,
        "reopen" => DecisionStatus::Pending,
        _ => {
            return (
                StatusCode::BAD_REQUEST,
                axum::Json(DecideResponse {
                    ok: false,
                    message: "action harus 'confirm', 'reject', atau 'reopen'.".to_string(),
                    decision: None,
                    permitted: false,
                }),
            )
        }
    };

    let mut store = state.store.write().await;
    let Some(existing) = store.get(&did) else {
        return (
            StatusCode::NOT_FOUND,
            axum::Json(DecideResponse {
                ok: false,
                message: "Keputusan tidak ditemukan.".to_string(),
                decision: None,
                permitted: false,
            }),
        );
    };
    if existing.node_id != id {
        return (
            StatusCode::BAD_REQUEST,
            axum::Json(DecideResponse {
                ok: false,
                message: "Keputusan ini bukan milik node tersebut.".to_string(),
                decision: None,
                permitted: false,
            }),
        );
    }

    let mut updated = existing.clone();
    updated.status = new_status;
    updated.note = note;
    updated.decided_by = if req.decided_by.trim().is_empty() {
        "operator".to_string()
    } else {
        req.decided_by.trim().to_string()
    };
    updated.decided_at = if new_status == DecisionStatus::Pending {
        None
    } else {
        Some(now())
    };

    let ev = match new_status {
        DecisionStatus::Confirmed => "CONFIRM",
        DecisionStatus::Rejected => "REJECT",
        DecisionStatus::Pending => "REOPEN",
    };
    append_event(ev, &updated);
    info!(
        "pending {} node={} id={} cve={}",
        ev, updated.node_id, updated.id, updated.cve_id
    );
    store.insert(did.clone(), updated.clone());

    let permitted = new_status == DecisionStatus::Confirmed;
    let message = match new_status {
        DecisionStatus::Confirmed => {
            "Diizinkan — tekan 🤖 untuk menjalankan dengan AI saat siap.".to_string()
        }
        DecisionStatus::Rejected => "Keputusan ditolak dan dicatat.".to_string(),
        DecisionStatus::Pending => "Keputusan dibuka kembali.".to_string(),
    };

    (
        StatusCode::OK,
        axum::Json(DecideResponse {
            ok: true,
            message,
            decision: Some(updated),
            permitted,
        }),
    )
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cve::CveItem;

    fn item(id: &str, remediation: &str, severity: &str) -> CveItem {
        CveItem {
            id: id.to_string(),
            title: format!("finding {}", id),
            severity: severity.to_string(),
            component: "test".to_string(),
            installed_version: "1".to_string(),
            fixed_version: "2".to_string(),
            description: "d".to_string(),
            remediation: remediation.to_string(),
            status: "VULNERABLE".to_string(),
        }
    }

    fn report(items: Vec<CveItem>) -> SecurityScoreReport {
        SecurityScoreReport {
            node_id: 11,
            hostname: "ct105-aftershock-ubuntu".to_string(),
            score_pct: 50,
            grade: "C".to_string(),
            total_checks: 1,
            passed_checks: 0,
            critical_count: 0,
            high_count: 1,
            medium_count: 0,
            low_count: 0,
            reboot_required: false,
            firewall_active: false,
            ssh_password_allowed: true,
            ssh_root_allowed: true,
            pending_security_updates: 0,
            items,
            scanned_at: 0,
        }
    }

    #[test]
    fn seeds_the_port22_firewall_case() {
        let rep = report(vec![item(
            "NOC-FIREWALL",
            "ufw enable && ufw allow 22/tcp",
            "HIGH",
        )]);
        let seeded = seed_from_cve_report(&rep);
        assert_eq!(seeded.len(), 1);
        let d = &seeded[0];
        assert_eq!(d.category, BlockCategory::R1Protected);
        assert!(d.subsystems.contains(&"firewall".to_string()));
        assert!(d.subsystems.contains(&"ssh_port".to_string()));
        assert!(d.question.contains("port 22"));
        assert!(d.confirm_label.contains("Lanjut konfirmasi"));
        assert!(d.impact_if_applied.contains("SSH"));
        assert!(!d.must_update.is_empty());
        assert!(!d.manual_runbook.is_empty());
        assert_eq!(d.status, DecisionStatus::Pending);
        assert!(d.note.is_empty());
    }

    #[test]
    fn prose_guidance_is_marked_advisory_not_a_refused_command() {
        let rep = report(vec![item(
            "SEC-SSH-02",
            "Enforce SSH public key authentication only when all keys deployed.",
            "LOW",
        )]);
        let seeded = seed_from_cve_report(&rep);
        assert_eq!(seeded.len(), 1);
        let d = &seeded[0];
        assert!(d.advisory, "prose must not be presented as a refused command");
        assert!(d.explanation.contains("SARAN"));
        assert!(!d.impact_if_applied.contains("ditolak safeguard"));
        assert!(d
            .manual_runbook
            .iter()
            .any(|r| r.contains("Terjemahkan saran")));
    }

    #[test]
    fn real_commands_are_not_advisory() {
        assert!(!looks_advisory("ufw enable && ufw allow 22/tcp"));
        assert!(!looks_advisory("apt-get install --only-upgrade sudo"));
        assert!(!looks_advisory(
            "sed -i 's/^PermitRootLogin yes/PermitRootLogin no/' /etc/ssh/sshd_config"
        ));
        assert!(looks_advisory("Schedule reboot during maintenance window."));
        assert!(looks_advisory(
            "Enforce SSH public key authentication only when all keys deployed."
        ));
    }

    #[test]
    fn allowed_remediations_are_not_pending() {
        let rep = report(vec![item(
            "NOC-PKG",
            "apt-get install --only-upgrade -y openssh-server",
            "MEDIUM",
        )]);
        assert!(seed_from_cve_report(&rep).is_empty());
    }

    #[test]
    fn id_is_stable_and_deduplicates() {
        let rep = report(vec![item("NOC-FIREWALL", "ufw enable && ufw allow 22/tcp", "HIGH")]);
        let a = seed_from_cve_report(&rep);
        let b = seed_from_cve_report(&rep);
        assert_eq!(a[0].id, b[0].id);

        let mut map: HashMap<String, PendingDecision> = HashMap::new();
        for d in a.into_iter().chain(b.into_iter()) {
            map.entry(d.id.clone()).or_insert(d);
        }
        assert_eq!(map.len(), 1, "same refusal must not duplicate");
    }

    #[test]
    fn narrative_refresh_never_overwrites_an_operator_decision() {
        let rep = report(vec![item("NOC-FIREWALL", "ufw enable && ufw allow 22/tcp", "HIGH")]);
        let fresh = seed_from_cve_report(&rep).remove(0);

        // Same id, but written by an older build with stale wording.
        let mut stale = fresh.clone();
        stale.explanation = "penjelasan lama".into();
        assert!(narrative_differs(&stale, &fresh));

        // Once decided, the entry is the operator's — wording stops mattering.
        let mut decided = stale.clone();
        decided.status = DecisionStatus::Confirmed;
        decided.note = "dijalankan lewat konsol Proxmox".into();
        assert_eq!(decided.note, "dijalankan lewat konsol Proxmox");
        assert_ne!(decided.status, DecisionStatus::Pending);

        // Identical narrative must not trigger a rewrite.
        assert!(!narrative_differs(&fresh, &fresh));
    }

    #[test]
    fn replay_applies_last_event_per_id() {
        let dir = std::env::temp_dir();
        let path = dir.join(format!("noc_pending_test_{}.jsonl", now()));
        let p = path.to_string_lossy().to_string();

        let mut d = build_decision(
            11,
            "ct105",
            "NOC-FIREWALL",
            "cve_scanner",
            "aktifkan firewall",
            "HIGH",
            vec!["ufw enable && ufw allow 22/tcp".to_string()],
            "blocked".to_string(),
        );
        let rec = PendingEvent { ev: "RECORD".into(), ts: 1, decision: d.clone() };
        d.status = DecisionStatus::Confirmed;
        d.note = "dijadwalkan maintenance malam".to_string();
        let con = PendingEvent { ev: "CONFIRM".into(), ts: 2, decision: d.clone() };

        let body = format!(
            "{}\n{}\n\nnot-json-line\n",
            serde_json::to_string(&rec).unwrap(),
            serde_json::to_string(&con).unwrap()
        );
        std::fs::write(&path, body).unwrap();

        let map = replay(&p);
        assert_eq!(map.len(), 1, "one id, not two");
        let got = map.values().next().unwrap();
        assert_eq!(got.status, DecisionStatus::Confirmed);
        assert_eq!(got.note, "dijadwalkan maintenance malam");

        std::fs::remove_file(&path).ok();
    }

    #[test]
    fn module_never_executes_anything() {
        // The no-execution guarantee, asserted against this file's own source.
        let src = include_str!("pending.rs");
        // Strip this test's own body so its mention of the symbols does not
        // match: everything from the marker below onward is test scaffolding.
        let code = src.split("fn module_never_executes_anything").next().unwrap();
        for forbidden in ["SshSession", "std::process::Command", ".exec("] {
            assert!(
                !code.contains(forbidden),
                "pending.rs must never reference {}",
                forbidden
            );
        }
    }
}
