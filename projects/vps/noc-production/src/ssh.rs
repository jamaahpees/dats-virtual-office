use crate::inventory::NodeInfo;
use async_trait::async_trait;
use russh::client::{Config, Handle, Handler};
use russh::Channel;
use russh_keys::key::PrivateKeyWithHashAlg;
use russh_keys::PublicKey;
use std::sync::Arc;
use tracing::{info, warn};

pub struct SshClientHandler;

#[async_trait]
impl Handler for SshClientHandler {
    type Error = russh::Error;

    async fn check_server_key(
        &mut self,
        _server_public_key: &PublicKey,
    ) -> Result<bool, Self::Error> {
        Ok(true)
    }
}

pub struct SshSession {
    pub channel: Channel<russh::client::Msg>,
    pub handle: Handle<SshClientHandler>,
}

impl SshSession {
    /// Try the dedicated NOC master key (NOC_SSH_KEY_PATH) for this user.
    /// Returns false on any failure so the caller falls through to the
    /// existing, untouched credential chain. A node that has not been
    /// enrolled yet keeps connecting exactly as it did before.
    async fn try_noc_master_key(
        handle: &mut Handle<SshClientHandler>,
        node: &NodeInfo,
    ) -> bool {
        let Ok(path) = std::env::var("NOC_SSH_KEY_PATH") else {
            return false;
        };
        if path.trim().is_empty() || !std::path::Path::new(&path).exists() {
            return false;
        }
        let Ok(key) = russh_keys::load_secret_key(&path, None) else {
            warn!("NOC master key at {} could not be loaded", path);
            return false;
        };
        let arc_key = Arc::new(key);
        let Ok(key_with_alg) = PrivateKeyWithHashAlg::new(arc_key, None) else {
            return false;
        };
        match handle
            .authenticate_publickey(&node.ssh_user, key_with_alg)
            .await
        {
            Ok(true) => {
                info!("SSH NOC master key auth succeeded for {}", node.hostname);
                true
            }
            _ => false,
        }
    }

    pub async fn authenticate(
        handle: &mut Handle<SshClientHandler>,
        node: &NodeInfo,
    ) -> Result<bool, Box<dyn std::error::Error + Send + Sync>> {
        // Dedicated NOC master key first, if enrolled on this node.
        if Self::try_noc_master_key(handle, node).await {
            return Ok(true);
        }

        // Try Key auth first if key path provided
        if let Some(ref key_path) = node.ssh_key_path {
            if std::path::Path::new(key_path).exists() {
                match russh_keys::load_secret_key(key_path, None) {
                    Ok(key) => {
                        let arc_key = Arc::new(key);
                        let algs = if arc_key.algorithm().is_rsa() {
                            vec![
                                Some(russh_keys::HashAlg::Sha256),
                                Some(russh_keys::HashAlg::Sha512),
                                None,
                            ]
                        } else {
                            vec![None]
                        };

                        for hash_alg in algs {
                            if let Ok(key_with_alg) =
                                PrivateKeyWithHashAlg::new(arc_key.clone(), hash_alg)
                            {
                                match handle
                                    .authenticate_publickey(&node.ssh_user, key_with_alg)
                                    .await
                                {
                                    Ok(true) => {
                                        info!(
                                            "SSH key auth succeeded for {} (alg: {:?})",
                                            node.hostname, hash_alg
                                        );
                                        return Ok(true);
                                    }
                                    Ok(false) => {
                                        warn!(
                                            "SSH key rejected for {} (alg: {:?})",
                                            node.hostname, hash_alg
                                        );
                                    }
                                    Err(e) => {
                                        warn!("SSH key auth error for {}: {}", node.hostname, e);
                                    }
                                }
                            }
                        }
                    }
                    Err(e) => {
                        warn!("Failed to load key {}: {}", key_path, e);
                    }
                }
            }
        }

        // Fallback to password auth
        if let Some(ref pwd) = node.password {
            match handle.authenticate_password(&node.ssh_user, pwd).await {
                Ok(true) => {
                    info!("SSH password auth succeeded for {}", node.hostname);
                    return Ok(true);
                }
                Ok(false) => {
                    warn!("SSH password rejected for {}", node.hostname);
                }
                Err(e) => {
                    warn!("SSH password auth error for {}: {}", node.hostname, e);
                }
            }
        }

        Ok(false)
    }

    pub async fn connect(
        node: &NodeInfo,
        cols: u32,
        rows: u32,
    ) -> Result<Self, Box<dyn std::error::Error + Send + Sync>> {
        let mut config = Config::default();
        config.inactivity_timeout = Some(std::time::Duration::from_secs(3600));
        let config = Arc::new(config);

        let target = format!("{}:{}", node.ssh_host, node.ssh_port);
        info!("Connecting SSH to {} ({})", node.hostname, target);

        let mut handle = russh::client::connect(config, &target, SshClientHandler).await?;

        let authenticated = Self::authenticate(&mut handle, node).await?;
        if !authenticated {
            return Err(format!("Authentication failed for node {}", node.hostname).into());
        }

        let channel = handle.channel_open_session().await?;
        channel
            .request_pty(false, "xterm-256color", cols, rows, 0, 0, &[])
            .await?;
        channel.request_shell(true).await?;

        Ok(Self { channel, handle })
    }

    pub async fn exec(
        node: &NodeInfo,
        cmd: &str,
    ) -> Result<String, Box<dyn std::error::Error + Send + Sync>> {
        let mut config = Config::default();
        config.inactivity_timeout = Some(std::time::Duration::from_secs(10));
        let config = Arc::new(config);

        let target = format!("{}:{}", node.ssh_host, node.ssh_port);
        let mut handle = russh::client::connect(config, &target, SshClientHandler).await?;

        let authenticated = Self::authenticate(&mut handle, node).await?;
        if !authenticated {
            return Err(format!("Authentication failed for node {}", node.hostname).into());
        }

        let mut channel = handle.channel_open_session().await?;
        channel.exec(true, cmd).await?;

        let mut output = Vec::new();
        while let Some(msg) = channel.wait().await {
            match msg {
                russh::ChannelMsg::Data { data } => {
                    output.extend_from_slice(&data);
                }
                russh::ChannelMsg::Eof | russh::ChannelMsg::Close => break,
                _ => {}
            }
        }

        Ok(String::from_utf8_lossy(&output).to_string())
    }
}
