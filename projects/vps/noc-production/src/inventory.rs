use rusqlite::{Connection, OpenFlags};
use serde::{Deserialize, Serialize};
use std::path::Path;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum AuthType {
    Key,
    Password,
    AgentOnly,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct NodeInfo {
    pub id: i64,
    pub hostname: String,
    pub display_name: String,
    pub public_ip: Option<String>,
    pub tailscale_ip: Option<String>,
    pub ssh_host: String,
    pub ssh_port: u16,
    pub ssh_user: String,
    pub auth_type: AuthType,
    #[serde(skip_serializing)]
    pub ssh_key_path: Option<String>,
    #[serde(skip_serializing)]
    pub password: Option<String>,
    pub status: String,
    pub role: String,
    /// ID of the parent hypervisor or host, if this node is a guest/container/VM.
    #[serde(default)]
    pub parent_id: Option<i64>,
    /// "hypervisor" | "guest" | "standalone" | "device"
    #[serde(default = "default_layer")]
    pub layer: String,
}

fn default_layer() -> String {
    "standalone".to_string()
}

const DEFAULT_PASSWORD: &str = "1@241223";

/// Return env-var override or fall back to the platform-native default path.
fn key_ed25519() -> String {
    std::env::var("NOC_KEY_ED25519").unwrap_or_else(|_| r"C:\Users\hanzc\.ssh\id_ed25519".to_string())
}
fn key_rsa_natanetwork() -> String {
    std::env::var("NOC_KEY_RSA_NATANETWORK").unwrap_or_else(|_| r"C:\Users\hanzc\.ssh\id_rsa_natanetwork".to_string())
}
fn key_truenas() -> String {
    std::env::var("NOC_KEY_TRUENAS").unwrap_or_else(|_| r"C:\Users\hanzc\.ssh\ssh-truenas_private_key_rsa".to_string())
}
fn db_path_str() -> String {
    std::env::var("NOC_DB_PATH").unwrap_or_else(|_| r"D:\coding\vps_manajemen\backend\data.db".to_string())
}

pub fn get_default_nodes() -> Vec<NodeInfo> {
    let ed25519   = key_ed25519();
    let rsa_nata  = key_rsa_natanetwork();
    let truenas_k = key_truenas();
    vec![
        NodeInfo {
            id: 1,
            hostname: "adnanpay-natanetwork".into(),
            display_name: "AdnanPay Natanetwork".into(),
            public_ip: Some("103.164.173.46".into()),
            tailscale_ip: None,
            ssh_host: "103.164.173.46".into(),
            ssh_port: 31988,
            ssh_user: "adnanpay".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(rsa_nata.clone()),
            password: Some("I4+;}fTEWJ?)5W]0".into()),
            status: "online".into(),
            role: "VPS / AdnanPay".into(),
            parent_id: None,
            layer: "standalone".into(),
        },
        NodeInfo {
            id: 2,
            hostname: "hanz".into(),
            display_name: "Hanz PC (Windows Host)".into(),
            public_ip: Some("127.0.0.1".into()),
            tailscale_ip: Some("100.98.48.33".into()),
            ssh_host: "127.0.0.1".into(),
            ssh_port: 22,
            ssh_user: "hanzc".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: None,
            status: "online".into(),
            role: "Windows 11 NOC Host".into(),
            parent_id: None,
            layer: "device".into(),
        },
        NodeInfo {
            id: 3,
            hostname: "aapanel".into(),
            display_name: "aaPanel Server".into(),
            public_ip: None,
            tailscale_ip: Some("100.76.198.36".into()),
            ssh_host: "100.76.198.36".into(),
            ssh_port: 9345,
            ssh_user: "root".into(),
            auth_type: AuthType::Password,
            ssh_key_path: None,
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Web Hosting Panel".into(),
            parent_id: Some(8),
            layer: "guest".into(),
        },
        NodeInfo {
            id: 4,
            hostname: "POCO F4".into(),
            display_name: "POCO F4 (Android)".into(),
            public_ip: None,
            tailscale_ip: Some("100.71.221.71".into()),
            ssh_host: "100.71.221.71".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::AgentOnly,
            ssh_key_path: None,
            password: None,
            status: "offline".into(),
            role: "Mobile Device".into(),
            parent_id: None,
            layer: "device".into(),
        },
        NodeInfo {
            id: 5,
            hostname: "hanz-GF65-Thin-10UE".into(),
            display_name: "MSI GF65 Laptop".into(),
            public_ip: None,
            tailscale_ip: Some("100.113.235.5".into()),
            ssh_host: "100.113.235.5".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: None,
            status: "offline".into(),
            role: "Laptop".into(),
            parent_id: None,
            layer: "device".into(),
        },
        NodeInfo {
            id: 6,
            hostname: "CT101".into(),
            display_name: "CT101 (Agent Profile)".into(),
            public_ip: None,
            tailscale_ip: Some("100.112.195.84".into()),
            ssh_host: "100.112.195.84".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "LXC 101 Container".into(),
            parent_id: Some(8),
            layer: "guest".into(),
        },
        NodeInfo {
            id: 7,
            hostname: "truenas".into(),
            display_name: "TrueNAS Scale".into(),
            public_ip: Some("192.168.123.2".into()),
            tailscale_ip: Some("100.64.84.58".into()),
            ssh_host: "100.64.84.58".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(truenas_k.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Storage / Nextcloud".into(),
            parent_id: Some(8),
            layer: "guest".into(),
        },
        NodeInfo {
            id: 8,
            hostname: "proxmox-hanz".into(),
            display_name: "Proxmox Hanz (PVE 8)".into(),
            public_ip: Some("192.168.123.250".into()),
            tailscale_ip: Some("100.102.66.20".into()),
            ssh_host: "100.102.66.20".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Password,
            ssh_key_path: None,
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Hypervisor Proxmox".into(),
            parent_id: None,
            layer: "hypervisor".into(),
        },
        NodeInfo {
            id: 9,
            hostname: "ct101-lxc".into(),
            display_name: "CT101 Debian (9router)".into(),
            public_ip: Some("100.112.195.84".into()),
            tailscale_ip: Some("100.112.195.84".into()),
            ssh_host: "100.112.195.84".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Router & LLM Gate".into(),
            parent_id: Some(8),
            layer: "guest".into(),
        },
        NodeInfo {
            id: 10,
            hostname: "arm-hanz".into(),
            display_name: "ARM Hanz Server".into(),
            public_ip: Some("100.121.156.51".into()),
            tailscale_ip: Some("100.121.156.51".into()),
            ssh_host: "100.121.156.51".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "ARM64 Compute Node".into(),
            parent_id: None,
            layer: "standalone".into(),
        },
        NodeInfo {
            id: 11,
            hostname: "VM-0-2-ubuntu".into(),
            display_name: "Tencent Cloud (Hermes)".into(),
            public_ip: Some("43.156.134.175".into()),
            tailscale_ip: Some("100.71.79.55".into()),
            ssh_host: "100.71.79.55".into(),
            ssh_port: 22,
            ssh_user: "ubuntu".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(rsa_nata.clone()),
            password: None,
            status: "online".into(),
            role: "Hermes Agent 24/7".into(),
            parent_id: None,
            layer: "standalone".into(),
        },
        NodeInfo {
            id: 12,
            hostname: "pirus".into(),
            display_name: "Pirus VPS".into(),
            public_ip: None,
            tailscale_ip: Some("100.94.89.123".into()),
            ssh_host: "100.94.89.123".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "VPS Agent Node".into(),
            parent_id: None,
            layer: "standalone".into(),
        },
        NodeInfo {
            id: 13,
            hostname: "ct104-preskal-ubuntu".into(),
            display_name: "CT104 PresKal (Ubuntu)".into(),
            public_ip: Some("192.168.123.235".into()),
            tailscale_ip: Some("100.74.78.52".into()),
            ssh_host: "100.74.78.52".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Key,
            ssh_key_path: Some(ed25519.clone()),
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "PresKal Target LXC".into(),
            parent_id: Some(8),
            layer: "guest".into(),
        },
        NodeInfo {
            id: 14,
            hostname: "proxmox-aftershock".into(),
            display_name: "Proxmox Aftershock (PVE 9.2)".into(),
            public_ip: Some("192.168.1.38".into()),
            tailscale_ip: Some("100.67.150.84".into()),
            ssh_host: "100.67.150.84".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Password,
            ssh_key_path: None,
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Aftershock Laptop PVE".into(),
            parent_id: None,
            layer: "hypervisor".into(),
        },
        NodeInfo {
            id: 15,
            hostname: "ct105-aftershock-ubuntu".into(),
            display_name: "CT105 Aftershock (Ubuntu 26)".into(),
            public_ip: Some("10.10.10.105".into()),
            tailscale_ip: Some("100.84.59.110".into()),
            ssh_host: "100.84.59.110".into(),
            ssh_port: 22,
            ssh_user: "root".into(),
            auth_type: AuthType::Password,
            ssh_key_path: None,
            password: Some(DEFAULT_PASSWORD.into()),
            status: "online".into(),
            role: "Ubuntu 26.04 Container".into(),
            parent_id: Some(14),
            layer: "guest".into(),
        },
    ]
}

pub fn load_inventory() -> Vec<NodeInfo> {
    let mut defaults = get_default_nodes();
    let db_path_owned = db_path_str();
    let db_path = Path::new(&db_path_owned);

    if !db_path.exists() {
        return defaults;
    }

    let conn = match Connection::open_with_flags(db_path, OpenFlags::SQLITE_OPEN_READ_ONLY) {
        Ok(c) => c,
        Err(_) => return defaults,
    };

    let mut stmt = match conn.prepare(
        "SELECT id, hostname, public_ip, tailscale_ip, ssh_port, ssh_user, ssh_key_path, auth_type, status, monitoring_type FROM vps_nodes"
    ) {
        Ok(s) => s,
        Err(_) => return defaults,
    };

    let rows = stmt.query_map([], |row| {
        let id: i64 = row.get(0)?;
        let hostname: String = row.get(1)?;
        let public_ip: Option<String> = row.get(2)?;
        let tailscale_ip: Option<String> = row.get(3)?;
        let ssh_port: Option<u16> = row.get(4)?;
        let ssh_user: String = row.get(5)?;
        let ssh_key_path: Option<String> = row.get(6)?;
        let auth_type_str: String = row.get(7)?;
        let status: Option<String> = row.get(8)?;

        let auth_type = match auth_type_str.to_lowercase().as_str() {
            "password" => AuthType::Password,
            "agent" => AuthType::AgentOnly,
            _ => AuthType::Key,
        };

        Ok((id, hostname, public_ip, tailscale_ip, ssh_port, ssh_user, ssh_key_path, auth_type, status))
    });

    if let Ok(rows) = rows {
        for row in rows.flatten() {
            let (id, hostname, public_ip, tailscale_ip, ssh_port, ssh_user, ssh_key_path, auth_type, status) = row;

            if let Some(existing) = defaults.iter_mut().find(|n| n.id == id || n.hostname.eq_ignore_ascii_case(&hostname)) {
                if let Some(tip) = tailscale_ip {
                    if !tip.trim().is_empty() {
                        existing.tailscale_ip = Some(tip.clone());
                        existing.ssh_host = tip;
                    }
                }
                if let Some(pip) = public_ip {
                    if !pip.trim().is_empty() && pip != "0.0.0.0" {
                        existing.public_ip = Some(pip.clone());
                        if existing.tailscale_ip.is_none() {
                            existing.ssh_host = pip;
                        }
                    }
                }
                if let Some(port) = ssh_port {
                    if port > 0 {
                        existing.ssh_port = port;
                    }
                }
                if !ssh_user.trim().is_empty() {
                    existing.ssh_user = ssh_user;
                }
                if let Some(key) = ssh_key_path {
                    if !key.trim().is_empty() {
                        existing.ssh_key_path = Some(key);
                    }
                }
                if let Some(stat) = status {
                    if !stat.trim().is_empty() {
                        existing.status = stat;
                    }
                }
                if existing.password.is_none() && (auth_type == AuthType::Password || existing.auth_type == AuthType::Password) {
                    existing.password = Some(DEFAULT_PASSWORD.into());
                }
                existing.auth_type = auth_type;
            }
        }
    }

    defaults
}
