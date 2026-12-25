"""Lecture des boîtes par IMAP. Rien n'est modifié : dossier ouvert en lecture seule, BODY.PEEK."""
import contextlib
import datetime as dt
import email
import email.policy
import imaplib
import re
import ssl
import time
from html.parser import HTMLParser
from urllib.parse import urlsplit

DELAI = 12
TAILLE = 400_000        # début du message : le texte vient avant les pièces jointes
MOIS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class CourrielErreur(RuntimeError):
    pass


@contextlib.contextmanager
def boite(compte):
    m = None
    try:
        m = imaplib.IMAP4_SSL(compte["serveur"], 993, timeout=DELAI,
                              ssl_context=ssl.create_default_context())
        try:
            m.login(compte["nom"], compte["mdp"])
        except imaplib.IMAP4.error:
            raise CourrielErreur(f"{compte['nom']} : connexion refusée, mot de passe "
                                 "d'application à refaire.") from None
        m.select("INBOX", readonly=True)
        yield m
    except (OSError, imaplib.IMAP4.error) as e:
        raise CourrielErreur(f"{compte['nom']} : boîte injoignable ({type(e).__name__}).") from None
    finally:
        if m is not None:
            with contextlib.suppress(OSError, imaplib.IMAP4.error):
                m.logout()


def essayer(compte):
    with boite(compte):
        pass


def _depuis(jours):
    j = dt.date.today() - dt.timedelta(days=jours)
    return f"{j.day}-{MOIS[j.month - 1]}-{j.year}"     # strftime dépendrait de la langue


def _entete(msg, nom):
    try:
        return re.sub(r"\s+", " ", str(msg[nom] or "")).strip()
    except Exception:                                  # en-tête malformé : jamais bloquant
        return ""


def _reponses(data):
    return [x for x in data if isinstance(x, tuple)]


def lister(compte, recherche="", non_lus=False, jours=30, n=10):
    """Derniers messages, du plus récent au plus ancien, et leur nombre total."""
    with boite(compte) as m:
        criteres = ["SINCE", _depuis(jours)] + (["UNSEEN"] if non_lus else [])
        if recherche:
            m.literal = recherche.encode()
            _, data = m.uid("SEARCH", "CHARSET", "UTF-8", *criteres, "TEXT")
        else:
            _, data = m.uid("SEARCH", *criteres)
        uids = (data[0] or b"").split()
        if not uids:
            return {"total": 0, "messages": []}
        _, data = m.uid("FETCH", b",".join(uids[-n:]).decode(),
                        "(UID FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
    messages = []
    for meta, brut in _reponses(data):
        uid = re.search(rb"UID (\d+)", meta)
        if uid:
            msg = email.message_from_bytes(brut, policy=email.policy.default)
            messages.append({"id": f"{compte['id']}-{uid[1].decode()}", "de": _entete(msg, "From"),
                             "sujet": _entete(msg, "Subject")[:200], "date": _entete(msg, "Date"),
                             "lu": b"\\Seen" in meta})
    messages.sort(key=lambda x: int(x["id"].rpartition("-")[2]), reverse=True)
    return {"total": len(uids), "messages": messages}


def _de_liste(msg):
    """Lettre d'information ou envoi en nombre, d'après les en-têtes prévus pour ça."""
    return bool(msg["List-Unsubscribe"]) or _entete(msg, "Precedence").lower() in ("bulk", "list", "junk")


def recents(compte, depuis, n=60):
    """Non lus reçus après `depuis` : ceux écrits à la personne, et le nombre d'envois en nombre."""
    with boite(compte) as m:
        # un jour de marge : SINCE ne connaît que la date, à l'heure du serveur
        jours = (dt.date.today() - depuis.date()).days + 1
        _, data = m.uid("SEARCH", "SINCE", _depuis(jours), "UNSEEN")
        uids = (data[0] or b"").split()[-n:]
        if not uids:
            return {"total": 0, "listes": 0, "messages": []}
        _, data = m.uid("FETCH", b",".join(uids).decode(), "(UID INTERNALDATE BODY.PEEK[HEADER.FIELDS "
                        "(FROM SUBJECT LIST-UNSUBSCRIBE PRECEDENCE)])")
    messages, listes = [], 0
    for meta, brut in _reponses(data):
        uid, recu = re.search(rb"UID (\d+)", meta), imaplib.Internaldate2tuple(meta)
        if not uid or (recu and time.mktime(recu) < depuis.timestamp()):
            continue
        msg = email.message_from_bytes(brut, policy=email.policy.default)
        if _de_liste(msg):
            listes += 1
        else:
            messages.append({"id": f"{compte['id']}-{uid[1].decode()}", "de": _entete(msg, "From")[:120],
                             "sujet": _entete(msg, "Subject")[:200]})
    messages.sort(key=lambda x: int(x["id"].rpartition("-")[2]), reverse=True)
    return {"total": len(messages), "listes": listes, "messages": messages}


class _Texte(HTMLParser):
    IGNORES = {"style", "script", "head", "title"}
    BLOCS = {"p", "br", "div", "tr", "li", "h1", "h2", "h3", "table"}

    def __init__(self):
        super().__init__()
        self.morceaux, self.ignore = [], 0

    def handle_starttag(self, tag, _attrs):
        if tag in self.IGNORES:
            self.ignore += 1
        elif tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORES:
            self.ignore = max(0, self.ignore - 1)

    def handle_data(self, data):
        if not self.ignore:
            self.morceaux.append(data)


def _lien(m):
    # une adresse complète peut contenir un secret (réinitialisation) et ne se lit pas à voix haute
    try:
        return f"[lien {urlsplit(m[0]).hostname or ''}]"
    except ValueError:
        return "[lien]"


def _partie(msg, genre):
    try:
        partie = msg.get_body(preferencelist=(genre,))
        corps = partie.get_content() if partie is not None else ""
    except (LookupError, ValueError, AttributeError):
        return ""
    if genre == "html":
        h = _Texte()
        h.feed(corps)
        h.close()
        corps = "".join(h.morceaux)
    return corps.strip()


def texte(msg, limite=6000):
    corps = _partie(msg, "plain") or _partie(msg, "html")      # souvent une partie texte vide
    corps = re.sub(r"https?://[^\s<>\"]+", _lien, corps)
    corps = re.sub(r"[^\S\n]+", " ", corps)
    corps = re.sub(r"\s*\n\s*\n\s*", "\n\n", corps).strip()
    return corps[:limite] + (" […]" if len(corps) > limite else "")


def lire(compte, uid):
    with boite(compte) as m:
        _, data = m.uid("FETCH", str(int(uid)), f"(BODY.PEEK[]<0.{TAILLE}>)")
    trouve = _reponses(data)
    if not trouve:
        raise CourrielErreur("Ce message n'existe plus dans la boîte de réception.")
    msg = email.message_from_bytes(trouve[0][1], policy=email.policy.default)
    return {"de": _entete(msg, "From"), "sujet": _entete(msg, "Subject"),
            "date": _entete(msg, "Date"), "texte": texte(msg) or "(message sans texte)"}
