# Journal des versions

Toutes les évolutions notables de Jarvis. Format inspiré de
[Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), versions en
[SemVer](https://semver.org/lang/fr/).

## [Non publié]

## [0.21.0] - 2026-12-29

### Ajouté
- **Écrire dans l'agenda** : « ajoute dentiste lundi à 15 h », « déplace-le à 17 h », « annule la réunion de jeudi ». Le rendez-vous est montré en entier et rien n'est écrit sans « Confirmer ». Un rendez-vous déjà pris à cette heure est signalé.
- **Agenda modifiable dans Comptes** : iCloud ou mawena.cloud, avec un mot de passe d'application (Google reste en lecture seule).

### Sécurité
- Seule la version montrée à l'écran est modifiée ou supprimée. Les rendez-vous répétés ou avec des invités ne sont pas touchés.

## [0.20.0] - 2026-12-29

### Ajouté
- **Listes** : « ajoute du lait aux courses », « qu'est-ce que j'ai à faire ? ». Communes à tous les appareils, visibles dans Mémoire.
- **Météo immédiate** (Lomé par défaut, villes du Togo d'abord).
- **Claude en renfort** : les questions qui demandent de réfléchir, comparer ou rédiger lui sont confiées (web seulement, aucun accès aux fichiers ; utilise le quota Claude).

## [0.19.0] - 2026-12-29

### Ajouté
- **Jarvis se souvient de vos échanges** : chaque tour de parole est gardé par le serveur (30 jours) et redonné à l'ouverture suivante, quel que soit l'appareil. « Qu'est-ce que je t'ai dit hier ? » : il cherche dans ces échanges.
- **Mémoire → Nos échanges** : les relire, en effacer un ou tous. Les réponses tirées des messages du téléphone ne sont pas écrites.

### Corrigé
- Jarvis n'oublie plus la conversation après un rechargement de la page, un redémarrage de l'appli, un changement de chat ou de voix.

## [0.18.0] - 2026-12-27

### Ajouté
- **« Hey Jarvis » à la française** : un second modèle, entraîné sur des voix françaises, écoute avec l'ancien. Prononcé à la française, le nom est reconnu dans environ un essai sur deux (34 sur 64, voix de synthèse avec bruit de micro), contre aucun avant. La prononciation anglaise est reconnue comme avant, sans plus de réveils pour rien (0,37 par heure sur 10,7 h de sons variés, contre 0,47 ; aucun sur 8 h de parole).

## [0.17.0] - 2026-12-27

### Ajouté
- **Brief sur l'accueil de CCS** : rendez-vous, rappels, messages à lire et travaux de la nuit, affichés sans passer par le modèle (demande CCS 2.45.0).

## [0.16.0] - 2026-12-27

### Ajouté
- **« Trie mes messages »** : courriels et messages du téléphone ensemble, « 26 non lus, 3 à lire », puis seulement ceux qui méritent l'attention. Lettres d'information, envois automatiques, groupes et « ok merci » sont comptés à part.
- **WhatsApp, Telegram et Gmail** lus dans les notifications du téléphone Android (demande l'appli CCS 2.43.0). Gardés 48 heures en mémoire vive, jamais écrits sur le disque. Jarvis lit, il ne répond pas.
- **Choix de la voix** : 12 voix à écouter (bouton **Voix**), ou « prends une voix de femme ».
- Le brief du matin annonce les messages non lus et le nombre à lire, téléphone compris.

### Corrigé
- **Jarvis ne s'entend plus parler** : pendant qu'il parle, le micro n'est transmis que si le son dépasse nettement son propre écho, appris sur l'appareil. On peut toujours lui couper la parole.

## [0.15.1] - 2026-12-26

### Corrigé
- **« Hey Jarvis » marche après une mise en veille à la main** : toucher le cercle coupait le micro si la case n'était pas cochée (panneau des chats). Le cercle et un long silence mettent maintenant en veille, comme « merci ». Fermer le panneau ou décocher la case coupe le micro.
- Micro perdu (appel, casque débranché, onglet suspendu) : Jarvis le reprend seul au lieu de se dire en veille sans rien entendre.

## [0.15.0] - 2026-12-26

### Ajouté
- **« Réactive la session Canapé »** : Jarvis réveille une session en veille ou arrêtée, avec ou sans consigne (« et dis-lui de continuer »). Demande CCS 2.41.0 sur la machine pour un réveil sans consigne.

### Corrigé
- Jarvis ne répond plus qu'une session en veille ne peut pas être réactivée ; il sait aussi qu'un message la réveille.

## [0.14.3] - 2026-12-26

### Corrigé
- « Suivant » : Jarvis sait quand le lecteur ne le propose pas, et le dit au lieu d'annoncer l'ordre envoyé.
- Message plus juste quand aucun PC n'annonce ses lecteurs (CCS 2.40.0 les annonce sans réglage).

## [0.14.2] - 2026-12-26

### Corrigé
- **Jarvis muet (« You exceeded your current quota »)** : le quota gratuit de la recherche Google, une fois vide, coupait toute la conversation. La recherche est maintenant un outil à part, avec une voie de secours ; si elle échoue, Jarvis continue de parler.
- Modèles de secours : `gemini-3.8-live`, puis `gemini-2.5-flash-native-audio-latest`.
- Le message affiché quand le quota de la voix est vide est en français.

## [0.14.1] - 2026-12-26

### Ajouté
- **« Merci », « au revoir », « arrête de m'écouter »** : Jarvis finit sa phrase, puis n'écoute plus que « Hey Jarvis ». « Merci de lancer les tests » reste une demande.

## [0.14.0] - 2026-12-26

### Ajouté
- **Dépannage d'un PC** : « pourquoi ce PC ne répond pas ? » teste le réseau, SSH puis CCS, dit la cause et affiche la commande.
- **Veille** : annonce un site en panne ou de retour, un certificat qui expire, le disque du serveur presque plein, le quota de Claude à 85 puis 95 %. Jamais entre 22 h et 7 h.
- **Quota et comptes** à la voix ; changer de compte se confirme à l'écran.
- **File de nuit** : un travail, en une ou plusieurs étapes, fait seul la nuit ou à l'heure dite, avec des droits confirmés à l'écran. Le brief du matin dit ce qui a fini ou échoué.
- **Bilan du soir** (20 h 30, réglable) : sessions finies, celles qui attendent, travaux planifiés, lendemain.
- **Reprise d'un projet** : feuille de route, derniers commits, fin de la dernière session.
- **Routines** : une suite d'étapes rejouée par son nom (« mode travail »).
- **Market à la voix**, sans jamais contacter un vendeur.
- **Montrer une photo ou l'écran** : une seule image, sur un geste.
- **Mémoire** : ce que Jarvis sait, les rappels et les routines se relisent et s'effacent ; les alertes se coupent au même endroit.
- `window.jarvisContexte` : l'appli iPhone de CCS donne la session du chat.

## [0.13.0] - 2026-12-26

### Ajouté
- **Ouvert depuis un chat de CCS** (2.35.0) : présentation compacte, écoute immédiate, et Jarvis sait de quelle session on parle (« dis-lui de… », « qu'est-ce qu'il a fait ? »).
- **Annonce d'un PC qui tombe ou revient** : après 90 secondes d'absence, jamais entre 22 h et 7 h, réglable dans le panneau Machines ou à la voix. Téléphones ignorés ; `machines_muettes` pour en taire d'autres.
- Charge de chaque PC du réseau, envoyée toutes les 20 secondes (CCS 2.35.0 sur le PC).

### Corrigé
- Si le navigateur retient le son faute de geste, Jarvis le dit au lieu de rester sur « Connexion… ».

## [0.12.0] - 2026-12-25

### Ajouté
- **Machines du réseau maillé en direct** : panneau « Machines » (en ligne ou non, liaison, dernière présence, charge), relu toutes les 2 secondes quand il est à l'écran.
- « Quelles machines sont en ligne ? » : Jarvis lit l'état au moment de la question. Les adresses ne sont pas envoyées au modèle.

### Corrigé
- `etat_du_reseau` ne donnait pas les machines au modèle, seulement les sessions.

## [0.11.0] - 2026-12-25

### Ajouté
- **Brief du matin** : « fais-moi le brief » donne les rendez-vous et rappels du jour, les courriels non lus des dernières 24 h (lettres d'information comptées à part), les sessions Claude finies dans la nuit et celles qui attendent une réponse.
- Annonce chaque matin à 7 h 30, heure réglable ou à couper dans « Comptes » ou à la voix. Elle ne contient que des nombres, une heure et des noms de sessions : jamais le texte d'un courriel ou d'un rendez-vous.

## [0.10.0] - 2026-12-25

### Ajouté
- **Passerelle avec CCS, en direct et dans les deux sens** (CCS 2.29.0) : panneau des sessions (état, avancement, sous-agents et leur dernière étape) mis à jour à chaque événement ; lire, écrire, répondre, autoriser, interrompre, arrêter, au doigt ou à la voix.
- Jarvis annonce les questions et autorisations de toutes les sessions ; réglable : rien, les questions, tout.
- **Code** : état des dépôts, mesures d'un projet, GitHub, envoi et récupération des commits, travaux types confiés à Claude (revue, sécurité, tests, correction, documentation, commit, version), revue ou audit planifiés.
- **Multimédia** : piloter ce qui joue sur le téléphone ou l'ordinateur, radios en direct dans la page et l'appli Android, recherche de musique et de vidéo.
- La page s'affiche en entier dans l'onglet Jarvis de CCS.

### Modifié
- « Qu'est-ce qui tourne ? » répond depuis l'état déjà en mémoire, sans attendre les machines injoignables.
- Un travail n'est plus annoncé fini tant que ses sous-agents tournent.

### Sécurité
- Autoriser une commande, pousser du code et planifier un travail demandent toujours « Confirmer » à l'écran. Un travail planifié est en lecture seule.
- Le code source n'est jamais envoyé à Google : seulement des chiffres, des noms de fichiers et des titres de commits.

## [0.9.0] - 2026-12-24

### Ajouté
- Courriels à la voix, en lecture seule : derniers messages, non lus, recherche, texte d'un message (Gmail, iCloud, Yahoo, mawena.cloud). Rien n'est marqué comme lu.
- Agenda à la voix, en lecture seule : Google Agenda, iCloud ou Outlook par leur adresse iCal, répétitions comprises.
- Écran « Comptes » : relier ou retirer une boîte ou un agenda ; chaque compte est essayé avant d'être gardé, son secret n'est jamais réaffiché.

### Sécurité
- Un courriel piégé ne peut pas faire agir Jarvis : après une lecture de courriel ou d'agenda, lancer Claude, écrire à une session et mémoriser demandent « Confirmer » à l'écran, et les cartes n'ont plus de lien.
- Les adresses contenues dans un courriel sont réduites au nom du site avant d'être envoyées à Google.

## [0.8.0] - 2026-12-24

### Ajouté
- Rappels, réveils et minuteurs à la voix, uniques ou répétés, gardés après un redémarrage.
- Jarvis prévient de lui-même : rappel qui sonne, travail de Claude terminé ou en attente d'une réponse. Un seul appareil parle, le micro reste coupé pendant l'annonce.
- Lire la dernière réponse d'une session, lui écrire, la suivre (CCS 2.28.0).
- Appli Android de CCS : « Hey Jarvis » écran éteint, avec ce même serveur.

### Sécurité
- Le serveur n'écoute plus sur un port local, que tout programme du VPS pouvait appeler sans Portier, mais sur une socket réservée à nginx et à son utilisateur.

## [0.7.0] - 2026-12-24

Refonte complète : plus besoin d'un PC.

### Ajouté
- Page web installable : « Hey Jarvis » reconnu sur l'appareil, conversation en direct avec Gemini Live, interruption à la voix.
- Serveur sur le VPS : jetons éphémères, état et commande des sessions CCS, confirmation à l'écran des arrêts, mémoire, cartes, recherche sur internet.

### Retiré
- Le cerveau Rust, les oreilles PC, Android et iPhone, la reconnaissance de la voix, les commandes du PC (musique, applications, veille) : tag `archive/jarvis-rust`.

## [0.6.4] - 2026-11-28

### Corrigé
- Conversation libre en local : délai de réponse porté de 20 à 35 s. Sur un vieux
  processeur, le modèle lisait encore la question quand le cerveau abandonnait
  (« L'IA locale ne répond pas »). Le budget d'attente des oreilles est respecté.

### Documentation
- `docs/ia-locale.md` : régler les threads, le contexte et les requêtes parallèles
  de LM Studio sur une petite machine sans carte graphique.

## [0.6.3] - 2026-11-28

### Corrigé

- Le cerveau envoie à LM Studio l'identifiant exact du modèle, éditeur compris
  (`qwen/qwen3.5-4b` quand la configuration dit `qwen3.5-4b`). Avant, LM Studio
  tentait de charger une seconde copie du modèle, manquait de mémoire, et Jarvis
  répondait « L'IA locale ne répond pas ».
- `jarvisctl status` et `jarvisctl doctor` reconnaissent aussi le modèle sous ce nom.

## [0.6.2] - 2026-11-28

### Corrigé

- **Cerveau lancé sans bureau ouvert** : l'unité `jarvis-brain` dépend de la session systemd de
  l'utilisateur (`default.target`) et non plus du bureau (`graphical-session.target`). Un PC
  redémarré sans session graphique (linger, couvercle fermé) sert de nouveau les oreilles ;
  avant, Jarvis restait injoignable (« connexion au port 7341 refusée »).
  `jarvisctl update` refait le lien d'activation si le cerveau était activé.
- **LM Studio au démarrage du PC** : `jarvis-lmstudio` réessaie toutes les 20 s quand
  `lms daemon up` échoue au démarrage (« no valid installation was found »).

## [0.6.1] - 2026-11-23

### Modifié

- **Oreilles multiples** : le bouton Jarvis (`wake` avec `score ≥ 2.0`, applis CCS) gagne
  toujours l'arbitrage, même contre une oreille favorisée par son biais ou quand l'oreille est
  coupée, et il est élu dès son arrivée, sans attendre la fin de la fenêtre. Une phrase
  entendue par plusieurs oreilles (iPhone, Pixel, PC, micros de la maison) reste traitée une
  seule fois, les autres reçoivent `Stop` ; fenêtre réglable par `[network]
  arbiter_window_ms` (300 ms par défaut).

## [0.6.0] - 2026-11-23

### Ajouté

- **Pilotage du réseau CCS à la voix** (`[ccs]`) : état du réseau, sessions qui tournent,
  sous-agents d'une session, arrêt d'un sous-agent ou d'une session, lancement d'une session sur
  un projet, par les méthodes `jarvis.*` du pont CCS. Outils `ccs_*` proposés à l'IA locale et à
  Claude d'appoint, phrases courantes reconnues sans IA. Les arrêts sont simulés d'abord : Jarvis
  lit la question de CCS et n'agit, sur la cible exacte, qu'après un « oui » ; toute autre réponse
  annule.
- **Pont `scripts/jarvis-pont-ccs`** : ordre `jarvis <méthode> <hex>` (méthodes `jarvis.*`
  publiques seulement), relayé au socket Unix du pont CCS de l'utilisateur.
- **`Skill::prepare`** : une compétence peut préparer une action risquée (simulation côté
  service, question rendue, arguments exacts du « oui ») avant que le cerveau ne la pose.

- **Cerveau Claude d'appoint** (`[cerveau]`) : en mode local, les phrases non sensibles vont à
  Claude par `claude -p` et le compte de CCS (`ccs meilleur` sur limite) ; fichiers personnels,
  secrets, santé, argent et micros de la maison sans ordre explicite restent en local. Repli
  automatique et silencieux sur l'IA locale. Réglage `routage = "auto" | "local" | "claude"`, `local` par défaut
  tant que la règle n'est pas validée ; catégories famille et adresse, mots trop larges resserrés.

- **Oreilles hors de la maison** : `scripts/jarvis-tunnel` relie une oreille Linux au cerveau
  par le tunnel Ricochet (TLS de bout en bout) ; oreille « bouton » (`wake` avec `score = 2.0`)
  pour les applis de CCS. Plan : [docs/oreilles-ccs.md](docs/oreilles-ccs.md).

## [0.5.0] - 2026-11-22

### Ajouté

- **Grands chantiers confiés à CCS** : « Jarvis, grand chantier sur CCS : ajoute X » confie
  une fonction entière à Claude Code sur le serveur, par la file de tâches de CCS (compte choisi
  selon le quota, reprise après limite, suivi sur ccs.mawena.cloud). Jarvis demande un « oui »,
  suit l'état (« où en est le chantier ? »), annule (« annule le chantier ») et annonce la fin
  avec le résumé de Claude. Section `[chantier]` de la configuration, jamais proposé à l'IA,
  voix reconnue et droit `agent` obligatoires.
- **Pont `scripts/jarvis-pont-ccs`** côté serveur, joint par une clé SSH limitée à lui seul
  (`command=…,restrict`) : quatre ordres vérifiés, seuls ses propres chantiers visibles, marche
  à suivre git flow imposée (branche feature poussée, jamais fusionnée). Voir
  [docs/chantiers.md](docs/chantiers.md).
- `jarvisctl doctor` : ligne « Grands chantiers » (pont joint, projets déclarés absents du serveur).
- Installation de Jarvis sur laptop-maison, couplé au CCS du serveur.

## [0.4.0] - 2026-11-17

Phase 9, mise en service : l'icône en dit plus, le PC peut rester éveillé sur secteur, et les
critères de réussite se mesurent. Rien ne change sans le demander : l'anti-veille est coupée
par défaut. Le cerveau et les oreilles se mettent à jour ensemble (`jarvisctl update`) ; une
oreille Android plus ancienne continue de marcher (les champs nouveaux sont facultatifs).

### Ajouté

- **Statut détaillé dans l'icône du PC** : l'infobulle donne le nombre d'oreilles connectées
  et la tâche d'agent en cours ; un sous-menu « Statut détaillé » liste les oreilles (personne,
  connectée ou non), les tâches de l'agent de code avec leur heure de départ et la dernière
  phrase entendue. Le cerveau pousse ces changements à chaque connexion d'oreille et à chaque
  départ ou fin de tâche (`StatusInfo.tasks`).
- **Option `inhibit_sleep_on_ac`** : tant que le portable est branché (ou sur un PC fixe), le
  cerveau bloque la mise en veille par `systemd-inhibit` ; le blocage tombe au débranchement et
  à l'arrêt du cerveau. `jarvisctl doctor` indique si l'option est active.
- **Mesures des critères de réussite** : une ligne par phrase traitée dans
  `~/.local/state/jarvis/mesures.jsonl` (durée, route, issue, oreille, texte ; jamais de son ;
  fichier 0600, rotation à 5 Mo). `jarvisctl mesures [--jours N] [--phrase texte]` les résume
  face aux objectifs : vitesse par route, réveils sans phrase par jour, doubles exécutions.
- Fiche d'essai [9.7](docs/essais/essai-9.7-mesures.md) : une journée de mesures.

## [0.3.0] - 2026-11-10

Jarvis ne se lance plus tout seul au démarrage du PC par défaut. Les installations existantes
gardent leur état d'activation.

### Modifié

- `jarvisctl install` démarre LM Studio, le cerveau et l'oreille **sans les activer** au
  démarrage du PC ; le message indique `jarvisctl enable` pour le faire.
- `jarvis-lmstudio.service` n'est plus jamais activé : le cerveau le réclame (`Wants=`) et le
  démarre avec lui. `jarvisctl disable` du cerveau le désactive aussi (anciennes installations).
- `jarvisctl update` n'active plus une unité nouvelle d'office ; l'oreille nouvelle n'est
  activée que si le cerveau l'est.
- `jarvisctl doctor` : « non lancé au démarrage » devient une information neutre (ℹ) pour le
  cerveau et l'oreille, sans effet sur le code de sortie.

### Ajouté

- `jarvisctl install --autostart` : rétablit l'ancien comportement (cerveau et oreille activés
  et démarrés avec `enable --now`).

## [0.2.0] - 2026-11-09

L'IA locale passe à Qwen3.5 4B servi par LM Studio : 56 phrases sur 56 comprises au banc
(`docs/ia-locale.md`) ; `llama3.2:3b` en comprenait 26 sur 31 (84 %) à l'ancien banc, plus court.

### Modifié

- **IA locale : Qwen3.5 4B servi par LM Studio** (API compatible OpenAI) à la place de
  `llama3.2:3b` servi par Ollama. Nouveau réglage `[local] provider = "lmstudio" | "ollama"`
  (LM Studio par défaut, `http://127.0.0.1:1234`) ; le backend Ollama reste disponible. La
  réflexion de Qwen3.5 est coupée, `keep_alive` devient le `ttl` de LM Studio (déchargement
  automatique), le modèle est préchauffé au démarrage.
- Nouvelle unité `jarvis-lmstudio.service`, installée, activée et retirée par `jarvisctl`, qui
  démarre le serveur LM Studio sans interface graphique (`lms daemon up`, `lms server start`) ;
  le cerveau la réclame. `jarvisctl status` affiche son état.
- `jarvisctl status` et `doctor` vérifient LM Studio (ou Ollama selon le réglage).

## [0.1.0] - 2026-11-09

Première préversion. Jarvis est utilisable au quotidien sur le PC, mais plusieurs essais en
conditions réelles restent à faire (voir « Limites connues »). La version `1.0.0` est prévue
après la mise en service (phase 9) et ces essais.

### Ajouté

- **Cerveau** (`jarvis-brain`, service systemd utilisateur) : comprend une phrase, choisit la
  compétence et répond.
  - Raccourcis sans IA pour les commandes courantes (« suivant », « pause », « lance VS Code »…),
    en une à deux secondes.
  - IA locale par Ollama (`llama3.2:3b`, préchauffé au démarrage) ou en ligne par Claude, au choix
    (`jarvis mode local` / `en-ligne`, ou à la voix) ; questions libres répondues en texte.
- **Compétences** : médias (MPRIS, volume PipeWire, touches multimédia en repli), lancement et mise
  au premier plan des applications et des jeux, veille / redémarrage / extinction (toujours
  confirmés par un « oui »).
- **Oreille du PC** (`jarvis-ear`, service systemd) : mot d'éveil « Jarvis » (rustpotter), fin de
  phrase détectée, bips, musique baissée pendant qu'on parle, icône GNOME avec menu (couper /
  réactiver l'écoute, coupure totale du micro, mode, statut).
- **Reconnaissance de la parole** Whisper `small` sur le PC (~1 s par phrase), vocabulaire réglable
  pour les noms rares.
- **Empreinte vocale** (CAM++) : seule la voix du propriétaire est obéie ; aucun son n'est
  enregistré sur le disque.
- **Voix de Jarvis** : synthèse Piper en français (voix « pierre »), ton majordome, réponses
  brèves, « annule » et « répète ».
- **Oreilles en réseau** : WebSocket sur TLS 1.3 (port 7341) avec certificat épinglé, découverte
  mDNS, appairage par code ou QR code (`jarvis pair`, `jarvis ears`, `jarvis unpair`), une seule
  oreille retenue quand plusieurs entendent la même phrase, réponse jouée sur cette oreille,
  message « le PC est endormi » quand le cerveau est injoignable.
- **Oreille Android** (Pixel 4 XL, Android 13) : appli Kotlin autour du cœur Rust commun
  (UniFFI), écoute continue écran éteint dans un service au premier plan, appairage par QR code,
  mot d'éveil enregistré sur le téléphone, notification permanente avec « Couper / Réactiver
  l'écoute » et « Coupure totale », démarrage automatique. Construction et installation par
  `scripts/android-build.sh` et `scripts/android-install.sh`.
- **Recherche sur internet** par SearXNG auto-hébergé (`jarvisctl searx up`), résumé vocal court,
  « ouvre les résultats », « lance la vidéo de… ».
- **Agent de code** : « finis les tests du projet X » confie la tâche à Claude Code en
  arrière-plan, dans un bac à sable, sur une branche à part, sans rien pousser ni fusionner ;
  suivi, arrêt et annonce de fin.
- **Personnes et rôles** : annuaire `people.toml`, rôles (outils permis, droit de confirmer, droit
  d'utiliser l'agent), chaque oreille rattachée à une personne, droits vérifiés avant chaque
  outil ; gestion par `jarvis person …` et `jarvis role …`.
- **`jarvisctl`** : installation, mise à jour, services, journaux et diagnostic complet
  (`doctor`) : modèles, voix, oreilles, réseau, pare-feu, agent, personnes.
- Documentation (`docs/`) et fiches d'essai pas à pas (`docs/essais/`).

### Limites connues

- Essais réels encore à faire : fausses détections sur une journée, autre voix ignorée, voix de
  Jarvis, oreilles en réseau, oreille Android, recherche à la voix et en ligne, agent de code,
  personnes et rôles.
- L'agent de code refuse de démarrer tant que le bac à sable (`bwrap`) n'est pas autorisé par
  AppArmor sur Ubuntu 24.04 (`jarvisctl doctor` l'indique).
- Oreille iOS pas encore faite (phase 10). Accès hors de la maison non prévu dans cette version.
- Le cerveau et les oreilles doivent être mis à jour ensemble (`jarvisctl update`).

[0.2.0]: https://github.com/mawena/Jarvis/releases/tag/v0.2.0
[0.1.0]: https://github.com/mawena/Jarvis/releases/tag/v0.1.0
