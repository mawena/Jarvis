# Feuille de route de Jarvis

Assistant vocal personnel. Règle : cocher une tâche dès qu'elle est terminée.

## Fait : Jarvis en Rust, cerveau sur le PC (tag `archive/jarvis-rust`)
- 0.1.0 à 0.4.0 : commandes vocales, reconnaissance de la voix, oreilles PC, Android et iPhone, agent de code, IA locale, grands chantiers par CCS.
- 0.5.0 à 0.6.4 : cerveau Claude d'appoint, pilotage du réseau CCS à la voix, oreilles hors de la maison.
- Les essais et tâches restés ouverts (matériel PC, portable) sont abandonnés avec la refonte.

## Jarvis sans PC, voix en direct (0.7.0) (en cours)
- [x] Serveur : jetons éphémères, outils CCS, confirmation à l'écran, mémoire
- [x] Page web : « Hey Jarvis » sur l'appareil, conversation, interruption, cartes
- [x] Essai de bout en bout avec une voix de synthèse
- [x] En ligne sur jarvis.mawena.cloud derrière Portier
- [ ] Essais réels à la voix sur le Pixel et l'iPhone (Charles)

## Toujours à l'écoute
- [ ] Appli Android : mot d'éveil écran éteint (service en avant-plan), même serveur
- [ ] Boutons Jarvis des applis CCS : ouvrir ce Jarvis (ils visent encore l'ancien cerveau)
- [ ] Suivre un travail lancé à Claude et annoncer sa fin
- [ ] Agenda, courriels, rappels et minuteurs
