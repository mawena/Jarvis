//! Relais CCS : hors du Wi-Fi du cerveau, l'oreille passe par le serveur CCS
//! (`wss://<serveur>/api/jarvis/oreille`), authentifiée par un jeton d'appareil CCS
//! (`Authorization: Bearer`). CCS ouvre le tunnel vers le cerveau, y fait le TLS épinglé
//! sur l'empreinte donnée (`?fp=`) et relaie les messages sans les lire : le protocole
//! de l'oreille (`hello`, `welcome`…) ne change pas.
//!
//! Le jeton d'appareil s'obtient par [`ccs_pair`] (`POST /api/pair` : identifiant, mot
//! de passe et code TOTP de CCS) ; il est gardé par [`RelayStore`] (`ccs.toml`, 0600).

use super::AsyncStream;
use jarvis_protocol::Fingerprint;
use rustls::pki_types::ServerName;
use rustls::{ClientConfig, RootCertStore};
use serde::{Deserialize, Serialize};
use std::fmt;
use std::fs;
use std::io;
use std::net::IpAddr;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::time::timeout;
use tokio_tungstenite::tungstenite::client::IntoClientRequest;
use tokio_tungstenite::tungstenite::http::{HeaderValue, StatusCode, header};
use tokio_tungstenite::tungstenite::protocol::WebSocketConfig;
use tokio_tungstenite::tungstenite::{self};
use tokio_tungstenite::{WebSocketStream, client_async_with_config};

const RELAY_FILE: &str = "ccs.toml";
/// Chemin du relais d'oreilles sur le serveur CCS.
const RELAY_PATH: &str = "/api/jarvis/oreille";
/// Chemin de l'appairage d'un appareil sur le serveur CCS.
const PAIR_PATH: &str = "/api/pair";
/// Délai de la connexion TCP et TLS, puis de la poignée de main WebSocket.
const STEP_TIMEOUT: Duration = Duration::from_secs(8);
/// Réponse de `POST /api/pair` (ccs-auth vérifie le mot de passe : lent exprès).
const PAIR_TIMEOUT: Duration = Duration::from_secs(20);
/// Réponse HTTP lue au plus (JSON de quelques lignes).
const MAX_RESPONSE: u64 = 64 << 10;

/// Serveur CCS et jeton d'appareil. `Debug` masque le jeton.
#[derive(Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct RelayConfig {
    /// Adresse du serveur CCS (`https://ccs.mawena.cloud`, ou `ccs.mawena.cloud`).
    pub server: String,
    /// Jeton d'appareil CCS (révocable depuis CCS).
    pub token: String,
}

impl fmt::Debug for RelayConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("RelayConfig")
            .field("server", &self.server)
            .field("token", &"***")
            .finish()
    }
}

/// Réglage du relais sur l'oreille (`ccs.toml`, 0600, dossier 0700). À part de
/// l'appairage : désappairer le cerveau ne déconnecte pas de CCS.
#[derive(Debug, Clone)]
pub struct RelayStore {
    dir: PathBuf,
}

impl RelayStore {
    pub fn new(dir: PathBuf) -> Self {
        RelayStore { dir }
    }

    pub fn load(&self) -> io::Result<Option<RelayConfig>> {
        let text = match fs::read_to_string(self.dir.join(RELAY_FILE)) {
            Ok(text) => text,
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e),
        };
        // Pas le texte dans l'erreur : il contient le jeton.
        toml::from_str(&text).map(Some).map_err(|e| {
            io::Error::new(
                io::ErrorKind::InvalidData,
                format!("{RELAY_FILE} illisible : {}", e.message()),
            )
        })
    }

    pub fn save(&self, config: &RelayConfig) -> io::Result<()> {
        let text = toml::to_string(config).map_err(io::Error::other)?;
        super::store::write_private(&self.dir, RELAY_FILE, text.as_bytes())
    }

    pub fn clear(&self) -> io::Result<()> {
        match fs::remove_file(self.dir.join(RELAY_FILE)) {
            Err(e) if e.kind() != io::ErrorKind::NotFound => Err(e),
            _ => Ok(()),
        }
    }
}

/// Route du lien, lue par l'interface (notification) : passe-t-il par CCS, CCS
/// a-t-il refusé le jeton d'appareil ? Tenu à jour avant chaque [`super::LinkState`].
#[derive(Debug, Default)]
pub struct RelayStatus {
    via_relay: AtomicBool,
    refused: AtomicBool,
}

impl RelayStatus {
    /// Connecté au cerveau par le relais CCS.
    pub fn via_relay(&self) -> bool {
        self.via_relay.load(Ordering::Relaxed)
    }

    /// CCS a refusé le jeton d'appareil (révoqué, expiré) : se reconnecter à CCS.
    pub fn refused(&self) -> bool {
        self.refused.load(Ordering::Relaxed)
    }

    pub(crate) fn set(&self, via_relay: bool, refused: bool) {
        self.via_relay.store(via_relay, Ordering::Relaxed);
        self.refused.store(refused, Ordering::Relaxed);
    }
}

/// Adresse du serveur CCS, découpée.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Endpoint {
    /// `https` (sinon `http`, réservé à la boucle locale : tests).
    pub tls: bool,
    /// Hôte sans crochets (nom ou IP).
    pub host: String,
    pub port: u16,
    /// Préfixe de chemin, sans `/` final (`""` le plus souvent).
    pub prefix: String,
}

impl Endpoint {
    /// `https://hôte[:port][/préfixe]`, ou `hôte` seul (https par défaut). `http://` n'est
    /// accepté que vers la boucle locale : le jeton ne circule jamais en clair.
    pub fn parse(server: &str) -> Result<Endpoint, String> {
        let server = server.trim();
        let (tls, rest) = if let Some(rest) = strip_prefix_ci(server, "https://") {
            (true, rest)
        } else if let Some(rest) = strip_prefix_ci(server, "http://") {
            (false, rest)
        } else if server.contains("://") {
            return Err("adresse du serveur CCS : https:// attendu".into());
        } else {
            (true, server)
        };
        let (authority, path) = match rest.find('/') {
            Some(i) => (&rest[..i], &rest[i..]),
            None => (rest, ""),
        };
        let prefix = path
            .split(['?', '#'])
            .next()
            .unwrap_or("")
            .trim_end_matches('/')
            .to_string();
        let default_port = if tls { 443 } else { 80 };
        let (host, port) = if let Some(after) = authority.strip_prefix('[') {
            let end = after.find(']').ok_or("adresse du serveur CCS illisible")?;
            let host = &after[..end];
            let port = match after[end + 1..].strip_prefix(':') {
                Some(p) => p.parse().map_err(|_| "port du serveur CCS illisible")?,
                None if after[end + 1..].is_empty() => default_port,
                None => return Err("adresse du serveur CCS illisible".into()),
            };
            (host.to_string(), port)
        } else {
            match authority.rsplit_once(':') {
                Some((host, port)) => (
                    host.to_string(),
                    port.parse().map_err(|_| "port du serveur CCS illisible")?,
                ),
                None => (authority.to_string(), default_port),
            }
        };
        if host.is_empty() || host.contains(['@', ' ']) {
            return Err("adresse du serveur CCS illisible".into());
        }
        if !tls && !is_loopback(&host) {
            return Err("adresse du serveur CCS : https:// obligatoire".into());
        }
        Ok(Endpoint {
            tls,
            host,
            port,
            prefix,
        })
    }

    /// `hôte[:port]` pour une URL ou l'en-tête `Host` (port omis s'il est celui par défaut).
    fn authority(&self) -> String {
        let host = if self.host.contains(':') {
            format!("[{}]", self.host)
        } else {
            self.host.clone()
        };
        let default_port = if self.tls { 443 } else { 80 };
        if self.port == default_port {
            host
        } else {
            format!("{host}:{}", self.port)
        }
    }

    fn relay_url(&self, fingerprint: &Fingerprint) -> String {
        let scheme = if self.tls { "wss" } else { "ws" };
        format!(
            "{scheme}://{}{}{RELAY_PATH}?fp={}",
            self.authority(),
            self.prefix,
            fingerprint.to_b64()
        )
    }

    /// Flux TCP, chiffré (autorités de certification usuelles) si `https`.
    async fn open(&self) -> io::Result<Box<dyn AsyncStream>> {
        let connect = async {
            let tcp = tokio::net::TcpStream::connect((self.host.as_str(), self.port)).await?;
            tcp.set_nodelay(true)?;
            if !self.tls {
                return Ok(Box::new(tcp) as Box<dyn AsyncStream>);
            }
            let name = ServerName::try_from(self.host.clone())
                .map_err(|e| io::Error::new(io::ErrorKind::InvalidInput, e))?;
            let tls = tokio_rustls::TlsConnector::from(web_client_config())
                .connect(name, tcp)
                .await?;
            Ok(Box::new(tls) as Box<dyn AsyncStream>)
        };
        timeout(STEP_TIMEOUT, connect)
            .await
            .map_err(|_| io::Error::new(io::ErrorKind::TimedOut, "serveur CCS muet"))?
    }
}

fn strip_prefix_ci<'a>(text: &'a str, prefix: &str) -> Option<&'a str> {
    let head = text.get(..prefix.len())?;
    head.eq_ignore_ascii_case(prefix)
        .then(|| &text[prefix.len()..])
}

fn is_loopback(host: &str) -> bool {
    host.eq_ignore_ascii_case("localhost")
        || host.parse::<IpAddr>().is_ok_and(|ip| ip.is_loopback())
}

/// TLS vers le serveur CCS : certificat public vérifié (racines de Mozilla), `ring`.
fn web_client_config() -> Arc<ClientConfig> {
    let roots = RootCertStore {
        roots: webpki_roots::TLS_SERVER_ROOTS.to_vec(),
    };
    let config =
        ClientConfig::builder_with_provider(Arc::new(rustls::crypto::ring::default_provider()))
            .with_safe_default_protocol_versions()
            .expect("ring prend en charge TLS 1.2 et 1.3")
            .with_root_certificates(roots)
            .with_no_client_auth();
    Arc::new(config)
}

/// Ouverture du relais.
pub(crate) enum RelayOpen {
    Open(WebSocketStream<Box<dyn AsyncStream>>),
    /// CCS refuse le jeton d'appareil (401, 403).
    Refused,
    /// Serveur CCS injoignable ou réponse inattendue.
    Unreachable,
}

/// Ouvre le WebSocket du relais (sans en-tête `Origin` : CCS le refuserait s'il n'est pas
/// le sien). Le `hello` part ensuite comme vers le cerveau.
pub(crate) async fn open_relay(
    relay: &RelayConfig,
    fingerprint: &Fingerprint,
    ws_config: WebSocketConfig,
) -> RelayOpen {
    let endpoint = match Endpoint::parse(&relay.server) {
        Ok(endpoint) => endpoint,
        Err(e) => {
            tracing::warn!("relais CCS : {e}");
            return RelayOpen::Unreachable;
        }
    };
    let mut request = match endpoint.relay_url(fingerprint).into_client_request() {
        Ok(request) => request,
        Err(e) => {
            tracing::warn!("relais CCS : adresse illisible : {e}");
            return RelayOpen::Unreachable;
        }
    };
    let Ok(bearer) = HeaderValue::from_str(&format!("Bearer {}", relay.token.trim())) else {
        tracing::warn!("relais CCS : jeton d'appareil illisible");
        return RelayOpen::Refused;
    };
    request.headers_mut().insert(header::AUTHORIZATION, bearer);
    let stream = match endpoint.open().await {
        Ok(stream) => stream,
        Err(e) => {
            tracing::debug!("relais CCS ({}) : {e}", endpoint.host);
            return RelayOpen::Unreachable;
        }
    };
    match timeout(
        STEP_TIMEOUT,
        client_async_with_config(request, stream, Some(ws_config)),
    )
    .await
    {
        Ok(Ok((ws, _))) => RelayOpen::Open(ws),
        Ok(Err(tungstenite::Error::Http(response)))
            if matches!(
                response.status(),
                StatusCode::UNAUTHORIZED | StatusCode::FORBIDDEN
            ) =>
        {
            tracing::warn!(
                "relais CCS : jeton d'appareil refusé ({})",
                response.status()
            );
            RelayOpen::Refused
        }
        Ok(Err(e)) => {
            tracing::debug!("relais CCS : WebSocket : {e}");
            RelayOpen::Unreachable
        }
        Err(_) => {
            tracing::debug!("relais CCS : délai dépassé");
            RelayOpen::Unreachable
        }
    }
}

/// Échec de la connexion à CCS ([`ccs_pair`]). Messages pour l'écran.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CcsLoginError {
    /// Adresse du serveur illisible.
    BadServer(String),
    /// Identifiant, mot de passe ou code refusé (message de CCS).
    Refused(String),
    /// Code TOTP manquant.
    CodeNeeded,
    /// Double authentification pas encore activée sur ce compte.
    Enroll,
    /// Trop d'essais : attendre ce nombre de secondes.
    Blocked(u64),
    Unreachable(String),
}

impl fmt::Display for CcsLoginError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            CcsLoginError::BadServer(m) | CcsLoginError::Refused(m) => f.write_str(m),
            CcsLoginError::CodeNeeded => f.write_str("code à 6 chiffres de CCS requis"),
            CcsLoginError::Enroll => {
                f.write_str("double authentification à activer d'abord sur CCS (version web)")
            }
            CcsLoginError::Blocked(s) => write!(f, "trop d'essais : réessayez dans {s} s"),
            CcsLoginError::Unreachable(m) => write!(f, "serveur CCS injoignable : {m}"),
        }
    }
}

impl std::error::Error for CcsLoginError {}

#[derive(Serialize)]
struct PairRequest<'a> {
    user: &'a str,
    password: &'a str,
    code: &'a str,
    name: &'a str,
}

#[derive(Deserialize)]
struct PairReply {
    #[serde(default)]
    status: String,
    #[serde(default)]
    token: Option<String>,
    #[serde(default)]
    message: Option<String>,
    #[serde(default)]
    retry_after: Option<f64>,
}

/// Connexion à CCS (`POST /api/pair`) : rend un jeton d'appareil nommé `name`, révocable
/// depuis CCS. Le mot de passe n'est ni gardé ni journalisé.
pub async fn ccs_pair(
    server: &str,
    user: &str,
    password: &str,
    code: &str,
    name: &str,
) -> Result<String, CcsLoginError> {
    let endpoint = Endpoint::parse(server).map_err(CcsLoginError::BadServer)?;
    let body = serde_json::to_string(&PairRequest {
        user: user.trim(),
        password,
        code: code.trim(),
        name: name.trim(),
    })
    .map_err(|e| CcsLoginError::Unreachable(e.to_string()))?;
    let request = format!(
        "POST {}{PAIR_PATH} HTTP/1.1\r\nHost: {}\r\nUser-Agent: jarvis-ear\r\n\
         Content-Type: application/json\r\nAccept: application/json\r\n\
         Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
        endpoint.prefix,
        endpoint.authority(),
        body.len()
    );
    let exchange = async {
        let mut stream = endpoint.open().await?;
        stream.write_all(request.as_bytes()).await?;
        stream.flush().await?;
        read_response(&mut stream).await
    };
    let raw = timeout(PAIR_TIMEOUT, exchange)
        .await
        .map_err(|_| CcsLoginError::Unreachable("pas de réponse".into()))?
        .map_err(|e| CcsLoginError::Unreachable(e.to_string()))?;
    let (status, body) = parse_response(&raw)
        .ok_or_else(|| CcsLoginError::Unreachable("réponse HTTP illisible".into()))?;
    if status != 200 {
        return Err(CcsLoginError::Unreachable(format!("erreur HTTP {status}")));
    }
    let reply: PairReply = serde_json::from_slice(&body)
        .map_err(|_| CcsLoginError::Unreachable("réponse de CCS illisible".into()))?;
    match reply.status.as_str() {
        "ok" => reply
            .token
            .filter(|t| !t.trim().is_empty())
            .ok_or_else(|| CcsLoginError::Unreachable("CCS n'a pas rendu de jeton".into())),
        "code" => Err(CcsLoginError::CodeNeeded),
        "enroll" => Err(CcsLoginError::Enroll),
        "blocked" => Err(CcsLoginError::Blocked(
            reply.retry_after.unwrap_or(60.0).max(1.0).ceil() as u64,
        )),
        _ => Err(CcsLoginError::Refused(reply.message.unwrap_or_else(|| {
            "identifiant, mot de passe ou code incorrect".into()
        }))),
    }
}

/// Lit la réponse jusqu'à la fermeture (au plus [`MAX_RESPONSE`]). Une fermeture TLS
/// sans `close_notify` après des données compte pour une fin normale.
async fn read_response(stream: &mut Box<dyn AsyncStream>) -> io::Result<Vec<u8>> {
    let mut raw = Vec::new();
    let mut limited = stream.take(MAX_RESPONSE);
    match limited.read_to_end(&mut raw).await {
        Ok(_) => Ok(raw),
        Err(e) if e.kind() == io::ErrorKind::UnexpectedEof && !raw.is_empty() => Ok(raw),
        Err(e) => Err(e),
    }
}

/// (code, corps) d'une réponse HTTP/1.1 ; corps `chunked` décodé.
fn parse_response(raw: &[u8]) -> Option<(u16, Vec<u8>)> {
    let end = raw.windows(4).position(|w| w == b"\r\n\r\n")?;
    let head = std::str::from_utf8(&raw[..end]).ok()?;
    let body = &raw[end + 4..];
    let mut lines = head.split("\r\n");
    let status = lines.next()?.split_whitespace().nth(1)?.parse().ok()?;
    let mut chunked = false;
    let mut length = None;
    for line in lines {
        let Some((name, value)) = line.split_once(':') else {
            continue;
        };
        let value = value.trim();
        if name.eq_ignore_ascii_case("transfer-encoding") {
            chunked = value.to_ascii_lowercase().contains("chunked");
        } else if name.eq_ignore_ascii_case("content-length") {
            length = value.parse::<usize>().ok();
        }
    }
    if chunked {
        return dechunk(body).map(|b| (status, b));
    }
    let body = match length {
        Some(n) => body.get(..n)?.to_vec(),
        None => body.to_vec(),
    };
    Some((status, body))
}

fn dechunk(mut body: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    loop {
        let line_end = body.windows(2).position(|w| w == b"\r\n")?;
        let size = std::str::from_utf8(&body[..line_end]).ok()?;
        let size = usize::from_str_radix(size.split(';').next()?.trim(), 16).ok()?;
        body = &body[line_end + 2..];
        if size == 0 {
            return Some(out);
        }
        out.extend_from_slice(body.get(..size)?);
        body = body.get(size + 2..)?;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;
    use tokio::net::TcpListener;

    #[test]
    fn adresse_du_serveur_decoupee() {
        let e = Endpoint::parse("https://ccs.mawena.cloud/").unwrap();
        assert_eq!(
            e,
            Endpoint {
                tls: true,
                host: "ccs.mawena.cloud".into(),
                port: 443,
                prefix: String::new()
            }
        );
        let e = Endpoint::parse(" ccs.mawena.cloud ").unwrap();
        assert!(e.tls && e.port == 443 && e.host == "ccs.mawena.cloud");
        let e = Endpoint::parse("HTTPS://exemple.fr:8443/ccs/").unwrap();
        assert_eq!((e.port, e.prefix.as_str()), (8443, "/ccs"));
        assert_eq!(e.authority(), "exemple.fr:8443");
        let e = Endpoint::parse("http://127.0.0.1:9000").unwrap();
        assert!(!e.tls && e.port == 9000);
        let e = Endpoint::parse("https://[::1]:444").unwrap();
        assert_eq!(
            (e.host.as_str(), e.authority()),
            ("::1", "[::1]:444".into())
        );
    }

    #[test]
    fn jeton_jamais_en_clair_hors_boucle_locale() {
        assert!(Endpoint::parse("http://ccs.mawena.cloud").is_err());
        assert!(Endpoint::parse("ftp://ccs.mawena.cloud").is_err());
        assert!(Endpoint::parse("https://").is_err());
        assert!(Endpoint::parse("https://moi@ccs.mawena.cloud").is_err());
        assert!(Endpoint::parse("https://ccs.mawena.cloud:abc").is_err());
    }

    #[test]
    fn url_du_relais_porte_l_empreinte() {
        let fp = Fingerprint::of_der(b"cert");
        let e = Endpoint::parse("https://ccs.mawena.cloud").unwrap();
        assert_eq!(
            e.relay_url(&fp),
            format!(
                "wss://ccs.mawena.cloud/api/jarvis/oreille?fp={}",
                fp.to_b64()
            )
        );
    }

    #[test]
    fn reglage_enregistre_en_0600() {
        let dir = tempfile::tempdir().unwrap();
        let store = RelayStore::new(dir.path().join("ccs"));
        assert_eq!(store.load().unwrap(), None);
        let config = RelayConfig {
            server: "https://ccs.mawena.cloud".into(),
            token: "jeton-ccs".into(),
        };
        store.save(&config).unwrap();
        assert_eq!(store.load().unwrap(), Some(config.clone()));
        let mode = fs::metadata(dir.path().join("ccs").join(RELAY_FILE))
            .unwrap()
            .permissions()
            .mode();
        assert_eq!(mode & 0o777, 0o600);
        assert!(!format!("{config:?}").contains("jeton-ccs"));
        store.clear().unwrap();
        store.clear().unwrap();
        assert_eq!(store.load().unwrap(), None);
    }

    #[test]
    fn reponse_http_decoupee() {
        let raw = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}xx";
        assert_eq!(parse_response(raw), Some((200, b"{}".to_vec())));
        let raw = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\n{\"a\r\n4\r\n\":1}\r\n0\r\n\r\n";
        assert_eq!(parse_response(raw), Some((200, b"{\"a\":1}".to_vec())));
        assert_eq!(parse_response(b"n'importe quoi"), None);
    }

    /// Faux serveur CCS : rend `reply` à une requête, la renvoie pour vérification.
    async fn fake_ccs(reply: &'static str) -> (String, tokio::task::JoinHandle<String>) {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        let task = tokio::spawn(async move {
            let (mut sock, _) = listener.accept().await.unwrap();
            let mut buf = vec![0; 4096];
            let mut got = Vec::new();
            loop {
                let n = sock.read(&mut buf).await.unwrap();
                got.extend_from_slice(&buf[..n]);
                let text = String::from_utf8_lossy(&got).to_string();
                if let Some(i) = text.find("\r\n\r\n")
                    && text[i + 4..].ends_with('}')
                {
                    break;
                }
            }
            let response = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\n\r\n{reply}",
                reply.len()
            );
            sock.write_all(response.as_bytes()).await.unwrap();
            sock.shutdown().await.unwrap();
            String::from_utf8(got).unwrap()
        });
        (format!("http://{addr}"), task)
    }

    #[tokio::test]
    async fn connexion_a_ccs_rend_le_jeton() {
        let (server, task) =
            fake_ccs(r#"{"status":"ok","user":"charles","token":"jeton-appareil"}"#).await;
        let token = ccs_pair(&server, " charles ", "mdp", "123456", "Pixel")
            .await
            .unwrap();
        assert_eq!(token, "jeton-appareil");
        let request = task.await.unwrap();
        assert!(request.starts_with("POST /api/pair HTTP/1.1\r\n"));
        assert!(!request.contains("Origin:"));
        let body = &request[request.find("\r\n\r\n").unwrap() + 4..];
        let body: serde_json::Value = serde_json::from_str(body).unwrap();
        assert_eq!(
            body,
            serde_json::json!({"user":"charles","password":"mdp","code":"123456","name":"Pixel"})
        );
    }

    #[tokio::test]
    async fn connexion_a_ccs_refusee() {
        let (server, _) = fake_ccs(
            r#"{"status":"refused","message":"Identifiant, mot de passe ou code incorrect"}"#,
        )
        .await;
        let e = ccs_pair(&server, "c", "x", "1", "Pixel").await.unwrap_err();
        assert_eq!(
            e,
            CcsLoginError::Refused("Identifiant, mot de passe ou code incorrect".into())
        );
        let (server, _) = fake_ccs(r#"{"status":"code"}"#).await;
        let e = ccs_pair(&server, "c", "x", "", "Pixel").await.unwrap_err();
        assert_eq!(e, CcsLoginError::CodeNeeded);
        let (server, _) = fake_ccs(r#"{"status":"blocked","retry_after":12.3}"#).await;
        let e = ccs_pair(&server, "c", "x", "1", "Pixel").await.unwrap_err();
        assert_eq!(e, CcsLoginError::Blocked(13));
    }

    #[tokio::test]
    async fn serveur_ccs_injoignable() {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        drop(listener);
        let e = ccs_pair(&format!("http://{addr}"), "c", "x", "1", "Pixel")
            .await
            .unwrap_err();
        assert!(matches!(e, CcsLoginError::Unreachable(_)), "{e:?}");
    }
}
