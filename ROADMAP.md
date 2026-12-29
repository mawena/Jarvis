# Feuille de route de Jarvis

Assistant vocal personnel. Règle : cocher une tâche dès qu'elle est terminée.

## Fait : Jarvis en Rust, cerveau sur le PC (tag `archive/jarvis-rust`)
- 0.1.0 à 0.4.0 : commandes vocales, reconnaissance de la voix, oreilles PC, Android et iPhone, agent de code, IA locale, grands chantiers par CCS.
- 0.5.0 à 0.6.4 : cerveau Claude d'appoint, pilotage du réseau CCS à la voix, oreilles hors de la maison.
- Les essais et tâches restés ouverts (matériel PC, portable) sont abandonnés avec la refonte.

## Fait : Jarvis sans PC
- 0.7.0 : voix en direct (Gemini Live), « Hey Jarvis » dans la page, outils CCS, confirmation à l'écran, derrière Portier.

## Toujours à l'écoute (0.8.0)
- [x] Rappels, réveils et minuteurs
- [x] Suivre un travail confié à Claude et annoncer sa fin ; lire une session et lui écrire
- [x] Appli Android (dans CCS) : mot d'éveil écran éteint, même serveur
- [x] Boutons Jarvis des applis CCS : ouvrir ce Jarvis
- [ ] Essais réels à la voix sur le Pixel et l'iPhone (Charles)

## Vie quotidienne (0.9.0) (en cours)
- [x] Courriels et agenda en lecture seule, écran « Comptes », confirmation après lecture (accord de Charles du 24/12/2026)
- [ ] Relier l'agenda réel et, s'il le veut, Gmail (Charles : adresse secrète et mot de passe d'application)

## Aux commandes de tout (0.10.0) (en cours)
- [x] Passerelle CCS en direct : panneau des sessions et des sous-agents, réponses, autorisations, interruption
- [x] Code : état, mesures, GitHub, synchronisation, travaux types, revues planifiées
- [x] Multimédia : lecteurs des appareils, radios, recherche de musique
- [x] La page entière dans l'onglet Jarvis de CCS
- [ ] Essai réel : musique du Pixel pilotée à la voix (Charles : appli CCS 2.29.0, accès aux notifications)

## Brief du matin (0.11.0) (en cours)
- [x] Brief à la demande et annonce à heure réglable : rendez-vous, rappels, courriels à lire, sessions de la nuit
- [ ] Premier brief réel, agenda et boîte mail reliés (Charles)

## Machines en direct (0.12.0) (terminée)
- [x] Réseau maillé lu à la source (`tailscaled`) : panneau « Machines » et réponse à la voix

## Dans les chats, et guet des PC (0.13.0) (en cours)
- [x] Panneau compact ouvert depuis un chat de CCS, au courant de la session
- [x] Annonce d'un PC qui tombe ou revient ; charge de chaque PC
- [ ] Essai réel à la voix depuis un chat (Charles)

## Tout Jarvis (0.14.0) (en cours)
- [x] Dépannage d'un PC : réseau, SSH, CCS, cause et commande
- [x] Veille : sites, certificats, disque, quota de Claude ; changement de compte
- [x] File de nuit, bilan du soir, travaux planifiés dans le brief
- [x] Reprise d'un projet, routines, Market à la voix
- [x] Mémoire, rappels et routines à relire et effacer ; photo ou écran montré à Jarvis
- [x] « Merci » ou « arrête de m'écouter » : retour en veille jusqu'à « Hey Jarvis » (0.14.1)
- [x] Recherche internet séparée de la conversation : son quota vide ne rend plus Jarvis muet (0.14.2)
- [x] Musique et vidéo des PC : lecteurs annoncés d'office, « suivant » impossible dit clairement (0.14.3, CCS 2.40.0)
- [x] Réveil d'une session en veille ou arrêtée, avec ou sans consigne (0.15.0, CCS 2.41.0)
- [x] « Hey Jarvis » entendu après une mise en veille par le cercle ou le silence, micro perdu repris (0.15.1)
- [ ] Essai réel à la voix, photo comprise, avec `gemini-4-live`

## Messages, tri et voix (0.16.0) (en cours)
- [x] Tri des non lus, courriels et téléphone ; brief avec « n à lire »
- [x] Messages WhatsApp, Telegram et Gmail par les notifications Android (CCS 2.43.0)
- [x] Choix parmi 12 voix, à l'écran ou à la voix
- [x] Jarvis ne s'entend plus parler : garde contre l'écho, web et Android
- [ ] Essai réel de l'écho au haut-parleur, et des messages (Charles)
- [x] « Hey Jarvis » à la française : second modèle, un essai sur deux reconnu, sans plus de faux réveils (0.18.0)
- [ ] Essayer « Hey Jarvis » à la française avec sa vraie voix (Charles)

## Accueil de CCS (0.17.0)
- [x] Brief du jour lu par l'accueil de CCS (web, Android, iPhone), sans passer par le modèle

## Mémoire des échanges (0.19.0)
- [x] Journal des échanges commun à tous les appareils, repris à chaque ouverture, cherchable et effaçable
- [x] Appli Android de CCS : envoyer et reprendre les échanges (CCS 3.4.0)

## Au quotidien (0.20.0)
- [x] Listes, météo immédiate, Claude en renfort

## Écrire dans l'agenda (0.21.0)
- [x] Créer, déplacer et annuler un rendez-vous, avec confirmation à l'écran à chaque fois (accord de Charles du 29/12/2026)
- [x] Agenda de mawena.cloud relié
- [ ] Relier l'agenda iCloud s'il le veut (Charles : mot de passe d'application)

## Plus proche de Jarvis (à venir)
- [ ] Commandes du téléphone Android : alarme, appel, SMS préparé, itinéraire, ouvrir une appli
- [ ] Rappels selon le lieu (« quand j'arrive au bureau »)
- [ ] Listes et échanges sur l'accueil de CCS
