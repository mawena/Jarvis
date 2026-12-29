# Jarvis

Assistant vocal personnel, en français, sur <https://jarvis.mawena.cloud> (derrière Portier).
Dis « Hey Jarvis » et parle : il répond à voix haute, se laisse interrompre, et agit sur les
sessions Claude Code de [CCS](https://ccs.mawena.cloud). Aucune machine puissante nécessaire.

## Utilisation
- Ouvrir le site sur le téléphone ou l'ordinateur, autoriser le micro, cocher « Écouter « Hey
  Jarvis » » (ou toucher le cercle). « Ajouter à l'écran d'accueil » l'installe comme une appli.
- « Qu'est-ce qui tourne ? », « demande à Claude de … dans le projet … », « arrête la session … »,
  « quel temps fait-il à Lomé ? », « retiens que … ».
- « Que répond Claude sur … ? », « dis-lui de continuer », « préviens-moi quand il a fini » : la fin
  d'un travail lancé par Jarvis est toujours annoncée.
- « Rappelle-moi de … dans dix minutes », « réveille-moi demain à 7 heures », « tous les jours à … ».
- Une annonce est affichée partout, dite par un seul appareil. Sur une page web, il faut avoir
  parlé à Jarvis une fois depuis son ouverture (règle des navigateurs pour le son).
- « Fais-moi le brief » : rendez-vous et rappels du jour, courriels à lire, sessions finies dans la nuit. Jarvis
  l'annonce aussi chaque matin (7 h 30, réglable dans **Comptes**), avec des nombres seulement.
- « J'ai des messages ? », « trie mes messages » : courriels et messages du téléphone, avec le nombre de non lus et
  ceux qui méritent l'attention. « Qu'est-ce que Awa m'a écrit sur WhatsApp ? ». Sur Android : appli CCS, Jarvis,
  « Lire mes messages » (il lit les notifications de WhatsApp, Telegram et Gmail). Impossible sur iPhone.
- « Prends une voix de femme », ou le bouton **Voix** : 12 voix à écouter.
- Pour lui couper la parole, parle un peu plus fort que lui, ou touche le cercle.
- « Lis-moi mes courriels non lus », « qu'est-ce que Awa m'a écrit ? », « qu'ai-je demain ? » : lecture
  seule, une fois la boîte ou l'agenda relié (bouton **Comptes**).
- « Ajoute dentiste lundi à 15 h », « déplace-le à 17 h », « annule la réunion de jeudi » : agenda iCloud ou mawena.cloud,
  toujours après « Confirmer ».
- « Qu'est-ce qui attend une réponse ? », « réponds PostgreSQL à Navi », « interromps CCS », « que fait le
  premier sous-agent ? », « annonce-moi tout ». Le panneau **Sessions** fait la même chose au doigt.
- « Quels projets ont du code à pousser ? », « mesure le projet Eye », « où en est GitHub pour CCS ? », « fais une
  revue de Jarvis », « chaque lundi à 7 heures, audit de sécurité de Portier ».
- « Mets la radio FIP », « mets en pause », « suivant », « baisse le son du téléphone ».
- « Merci », « au revoir », « arrête de m'écouter », toucher le cercle ou un long silence : il n'écoute plus que « Hey Jarvis », même si la case n'était pas cochée.
- « Pourquoi ce PC ne répond pas ? » : Jarvis teste le réseau, SSH puis CCS, dit la cause et affiche la commande.
- « Où en était CCS ? » : feuille de route, derniers commits, fin de la dernière session.
- « Cette nuit, lance les tests de Jarvis, puis prépare la version » : gardé dans la file de CCS, avec les droits que tu
  confirmes à l'écran. Une étape ratée arrête la suite ; le brief du matin dit ce qui a fini ou échoué.
- « Il me reste combien de quota ? », « passe sur l'autre compte ».
- « Trouve-moi un frigo à moins de 100 000 » : Market de Lomé. Jarvis ne contacte jamais un vendeur.
- « Mode travail », « crée une routine dodo : coupe la musique et dis-moi ce que j'ai demain ».
- « Fais-moi le bilan » : annoncé aussi chaque soir (20 h 30, réglable dans **Comptes**).
- **Montrer une photo** ou **l'écran** : une seule image, envoyée à Google quand tu touches le bouton.
- Alertes, de 7 h à 22 h : site en panne, certificat qui expire, disque du serveur presque plein, quota de Claude à
  85 puis 95 %. Elles se coupent dans **Mémoire**, où tout ce que Jarvis retient se relit et s'efface.
- Autoriser une commande, pousser du code, planifier un travail, arrêter une session ou un sous-agent demande de toucher « Confirmer ».
- La page web (ou l'onglet Jarvis de CCS) doit rester ouverte, écran allumé. **Sur Android, l'appli CCS** (Plus → Parler à Jarvis)
  écoute « Hey Jarvis » écran éteint.

## Comment ça marche
```
navigateur ── « Hey Jarvis » reconnu sur l'appareil (openWakeWord)
     │ voix, en direct (jeton éphémère)
     ▼
Gemini Live ── demande un outil ──► navigateur ──► serveur Jarvis (VPS) ──► pont CCS
```
Le pont CCS pousse aussi ses événements au serveur Jarvis (`jarvis.watch`, CCS 2.29.0) : panneau et
annonces suivent en moins d'une seconde. Les sessions des autres machines sont relues chaque minute.

Le panneau **Machines** lit le client `tailscale` du serveur (`/run/tailscale/tailscaled.sock`) toutes les
2 secondes quand il est à l'écran ; la charge des autres PC vient de CCS (`network.loads`, envoyée par chaque
PC toutes les 20 secondes). Un PC absent plus de 90 secondes, ou de retour, est annoncé entre 7 h et 22 h ;
`machines_muettes = ["nom"]` dans `jarvis.toml` en fait taire un.

La veille (`jarvis/veille.py`) lit les sites servis par nginx sous `mawena.cloud` et les essaie toutes les 5 minutes.
Un site n'est surveillé qu'après avoir répondu une fois, et dit en panne après deux échecs de suite ;
`sites_ignores = ["nom"]` dans `jarvis.toml` en écarte un.

Dans un chat de CCS, la page s'ouvre en panneau compact : CCS lui donne la session en cours par
`postMessage`, et « ici » la désigne dans les outils.

L'appli Android suit le même chemin, ses outils passant par le pont CCS (`jarvis.live`).
La voix ne passe pas par le VPS : c'est le chemin le plus court. La clé Gemini reste sur le VPS.

## Vie privée et limites
- Vos échanges sont gardés 30 jours sur le serveur (`~/.local/share/jarvis/echanges.json`), communs à tous les appareils, pour que Jarvis reprenne le fil ; ils se relisent et s'effacent dans **Mémoire**.
- **Au quotidien** : listes (courses, à faire), météo immédiate, et Claude pour réfléchir, comparer ou rédiger (`claude -p`, web seulement ; utilise le quota Claude).
- Avant « Hey Jarvis », rien ne quitte l'appareil. Ensuite la voix, les réponses, la mémoire et le
  résultat des outils (noms de sessions et de projets) vont à Google. **Avec une clé gratuite,
  Google peut s'en servir pour améliorer ses produits** ; une clé payante l'évite.
- Les courriels et rendez-vous lus par Jarvis vont donc aussi à Google, seulement quand il les lit.
- Un courriel est écrit par n'importe qui : pendant les deux heures qui suivent une lecture, lancer
  Claude, écrire à une session ou mémoriser demande de toucher « Confirmer ».
- Le code source n'est jamais donné à Gemini : mesures, noms de fichiers et titres de commits seulement.
  Les demandes de Claude (commande à autoriser, question) le sont, pour être dites.
- Piloter le téléphone demande l'appli CCS ouverte et son accès aux notifications (Plus → Son).
- Quotas gratuits de Google variables selon le modèle ; le second modèle sert de secours.
- Jarvis ne vérifie pas la voix : la protection est la connexion Portier (ou celle de l'appli CCS).
- Le serveur n'écoute que sur une socket réservée à nginx et à son utilisateur ; aucun port ouvert.

## Installation (VPS)
```bash
dns ajouter jarvis CNAME mawena.cloud.
ccs root -- bash deploiement/installer.sh
```
Il faut CCS (`ccs-serveur`), Python 3.11+ avec `aiohttp` et `recurring_ical_events` (posé par l'installeur), et une clé Gemini dans
`~/.config/gemini/cle` (600).

## Comptes
| Compte | Ce qu'il faut |
|---|---|
| Gmail, iCloud, Yahoo, mawena.cloud | l'adresse et un **mot de passe d'application** (jamais le mot de passe du compte) |
| Google Agenda | Paramètres → ton agenda → « Adresse secrète au format iCal » (sur ordinateur) |
| iCloud, Outlook (lecture) | l'adresse iCal d'un agenda partagé ou publié |
| iCloud, mawena.cloud (écriture) | l'adresse et un **mot de passe d'application** ; Jarvis n'écrit qu'après « Confirmer » |

Les secrets sont dans `~/.local/share/jarvis/comptes.json` (600). Pour couper l'accès : « Retirer »,
puis révoquer le mot de passe d'application ou réinitialiser l'adresse secrète chez le fournisseur.

## Configuration (facultative) : `~/.config/jarvis/jarvis.toml`
| Clé | Défaut | Rôle |
|---|---|---|
| `voix` | `Charon` | voix Gemini |
| `modeles` | `gemini-4-live`, `gemini-3.8-live`, `gemini-2.5-flash-native-audio-latest` | essayés dans l'ordre |
| `silence_s` | `25` | la conversation se ferme après ce silence |
| `cadre` | `https://ccs.mawena.cloud` | seul site qui peut afficher la page dans un cadre |
| `nom`, `langue`, `fuseau`, `socket`, `cle`, `memoire`, `rappels` | | voir `jarvis/config.py` |

Données : `~/.local/share/jarvis/` (`memoire.json`, `rappels.json`, `comptes.json`, `suivi.json`).

## Structure
- `jarvis/` : serveur (jetons, outils, mémoire, rappels, courriels, agenda, code, médias, passerelle CCS, suivi des travaux, annonces, brief du matin) ; `web/` : interface ; `deploiement/` ; `tests/`
- Tests : `python3 -m unittest tests/test_*.py`
- L'ancien Jarvis (Rust, cerveau sur PC) : tag `archive/jarvis-rust`.

## Licences
MIT (voir `LICENSE`). `web/vendor/` : onnxruntime-web (MIT), `hey_jarvis_fr.onnx` (entraîné pour ce projet) et modèles openWakeWord
(Apache 2.0 pour le code, **CC BY-NC-SA 4.0 pour les modèles** : usage non commercial).
