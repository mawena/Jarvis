# Jarvis

Assistant vocal personnel, en français, sur <https://jarvis.mawena.cloud> (derrière Portier).
Dis « Hey Jarvis » et parle : il répond à voix haute, se laisse interrompre, et agit sur les
sessions Claude Code de [CCS](https://ccs.mawena.cloud). Aucune machine puissante nécessaire.

## Utilisation
- Ouvrir le site sur le téléphone ou l'ordinateur, autoriser le micro, cocher « Écouter « Hey
  Jarvis » » (ou toucher le cercle). « Ajouter à l'écran d'accueil » l'installe comme une appli.
- « Qu'est-ce qui tourne ? », « demande à Claude de … dans le projet … », « arrête la session … »,
  « quel temps fait-il à Lomé ? », « retiens que … ».
- Arrêter une session ou un sous-agent demande de toucher « Confirmer ».
- La page doit rester ouverte, écran allumé : un site web ne peut pas écouter téléphone verrouillé.

## Comment ça marche
```
navigateur ── « Hey Jarvis » reconnu sur l'appareil (openWakeWord)
     │ voix, en direct (jeton éphémère)
     ▼
Gemini Live ── demande un outil ──► navigateur ──► serveur Jarvis (VPS) ──► pont CCS
```
La voix ne passe pas par le VPS : c'est le chemin le plus court. La clé Gemini reste sur le VPS.

## Vie privée et limites
- Avant « Hey Jarvis », rien ne quitte l'appareil. Ensuite la voix, les réponses, la mémoire et le
  résultat des outils (noms de sessions et de projets) vont à Google. **Avec une clé gratuite,
  Google peut s'en servir pour améliorer ses produits** ; une clé payante l'évite.
- Quotas gratuits de Google variables selon le modèle ; le second modèle sert de secours.
- Jarvis ne vérifie pas la voix : la protection est la connexion Portier.

## Installation (VPS)
```bash
dns ajouter jarvis CNAME mawena.cloud.
ccs root -- bash deploiement/installer.sh
```
Il faut CCS (`ccs-serveur`), Python 3.11+ avec `aiohttp`, et une clé Gemini dans
`~/.config/gemini/cle` (600).

## Configuration (facultative) : `~/.config/jarvis/jarvis.toml`
| Clé | Défaut | Rôle |
|---|---|---|
| `voix` | `Charon` | voix Gemini |
| `modeles` | `gemini-4-live`, `gemini-live-1` | essayés dans l'ordre |
| `silence_s` | `25` | la conversation se ferme après ce silence |
| `nom`, `langue`, `port`, `cle`, `memoire` | | voir `jarvis/config.py` |

Mémoire : `~/.local/share/jarvis/memoire.json`.

## Structure
- `jarvis/` : serveur (jetons, outils, mémoire) ; `web/` : interface ; `deploiement/` ; `tests/`
- Tests : `python3 -m unittest tests.test_jarvis`
- L'ancien Jarvis (Rust, cerveau sur PC) : tag `archive/jarvis-rust`.

## Licences
MIT (voir `LICENSE`). `web/vendor/` : onnxruntime-web (MIT) et modèles openWakeWord
(Apache 2.0 pour le code, **CC BY-NC-SA 4.0 pour les modèles** : usage non commercial).
