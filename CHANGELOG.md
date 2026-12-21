# Changelog

## 3.3.7

- Remplace la v3.3.6, publiée sans zip (tag créé avant la mise à jour de la version).
- Correctif : « Conso aujourd'hui » affichait environ 25 390 kWh au lieu d'environ 11 kWh. Le total cumulé du bâtiment ne baisse plus pendant un redémarrage (plus de fausse remise à zéro dans les statistiques). Le panneau prend les capteurs du jour pour Aujourd'hui et la somme des compteurs des pièces pour 7 jours, 30 jours, 12 mois et Par année.

## 3.3.6

- Correctif : « Conso aujourd'hui » affichait environ 25 390 kWh au lieu d'environ 11 kWh. Le total cumulé du bâtiment (total_increasing) baissait au redémarrage, tant qu'un compteur n'était pas encore chargé, et le recorder y voyait une remise à zéro (faux « change » de plusieurs milliers de kWh). Le total n'est plus publié tant qu'une source manque. Le panneau prend les capteurs du jour pour Aujourd'hui et la somme des compteurs des pièces pour les autres périodes (KPI, barres par bâtiment, graphique, vue Par année).

## 3.3.5

- Panneau latéral : nouveaux blocs.
  - « Températures des pièces » : une courbe par pièce, consigne en pointillés sur 24 h, moyenne et bande min/max sur 7 jours, 30 jours ou 12 mois, légende cliquable pour masquer une pièce. Un choix Température / Humidité affiche les courbes d'humidité.
  - « Consommation par radiateur » : temps de chauffe et kWh de la période, 🔌 compteur réel ou ≈ estimation, ligne Σ Total.
  - « Puissance des radiateurs » : mini-cartes avec la puissance en W et une courbe de la période, à partir du capteur de puissance de l'appareil du compteur lié.
  - « Sondes » : température, humidité et pile de la sonde de chaque pièce, mise en évidence quand elle est indisponible.
  - Le capteur « Température de la pièce » expose maintenant sa sonde source (attribut `sonde`).

## 3.3.4

- Correctif panneau : la consommation par pièce sur 7 jours, 30 jours, 12 mois ou par année affichait 0.00 kWh. Le panneau utilise maintenant le compteur d'énergie réel lié au radiateur au lieu de l'estimation, avec conversion en kWh. Le « Journal d'activité » affichait « Journal indisponible (Unknown error) » : l'identifiant du bâtiment était envoyé au logbook comme une entité. Le vrai message d'erreur s'affiche désormais.

## 3.3.3

- Panneau latéral : vue « Par année » dans « Répartition & Historique ». Elle montre la consommation et le temps de chauffe de chaque année civile qui a des statistiques (2026, 2025…, de la plus récente à la plus ancienne), avec le détail par pièce et par bâtiment de l'année choisie.
- Panneau latéral : barre « Période » en haut (Aujourd'hui / 7 jours / 30 jours / 12 mois, périodes glissantes, ouverture toujours sur Aujourd'hui). Elle pilote les KPI consommation et temps de chauffe (« Conso aujourd'hui / 7 derniers jours / 30 derniers jours / 12 derniers mois »), les kWh et le temps de chauffe des tuiles radiateurs, ainsi que « Répartition & Historique ». Cette section garde son propre sélecteur, que l'on peut changer seul. Les valeurs viennent des statistiques longue durée.
- Panneau latéral : « Répartition & Historique » par période. Il affiche la consommation et le temps de chauffe par pièce et par bâtiment, avec un graphique dans le temps tiré des statistiques longue durée de Home Assistant. Nouveau « Journal d'activité » en bas du panneau (logbook filtrable par bâtiment ou radiateur, bouton « Voir plus »). Le temps de chauffe par pièce s'affiche désormais (clés des capteurs corrigées).

## 3.3.2

- Correctif : le panneau latéral « Chauffage » n'apparaissait pas après le démarrage (l'entrée du central en cours de setup était ignorée et le panneau était aussitôt retiré).

## 3.3.1

- Correctif : plus d'erreur « Unable to remove unknown job listener » au déchargement ou au rechargement après le démarrage de Home Assistant (écouteur `homeassistant_started` des notifications remplacé par `async_at_started`).

## 3.3.0

- **Panneau latéral « Chauffage »** dans la barre gauche de Home Assistant (icône `mdi:radiator`), enregistré automatiquement via `panel_custom` : vue globale (pièces en chauffe, temps de chauffe, consommation jour et totale, alertes actives), onglets multi-bâtiments, contrôle complet du thermostat central, interrupteur Mode Vacances avec date de fin, présence, calendrier, saison, grille des radiateurs avec contrôles rapides (`motif_ordre`, repli non supporté, fenêtres, sondes) et barres de répartition par pièce et par bâtiment. Compatible thème clair/sombre et responsive mobile/PC. Options sur le central : afficher/masquer (`panel_enabled`, actif par défaut), titre (`panel_title`) et accès réservé aux administrateurs (`panel_admin_only`).

## 3.2.2

- **Éco régulé sur sa consigne** (option activée par défaut sur le thermostat central, `regulate_eco`) : en mode Éco (calendrier inactif, absence ou choix manuel), l'ordre Éco est envoyé sous `consigne_eco - 0,5 °C` et Arrêt au-dessus de `consigne_eco`, sans jamais remonter en Confort. Désactivable si la régulation Éco est déjà gérée par l'abaissement interne des radiateurs.
- **Mode Vacances par bâtiment** : nouvel interrupteur `Mode vacances` sur chaque thermostat central, avec date de fin facultative (`AAAA-MM-JJ`) et choix de l'ordre : **Arrêt avec garde-fou hors-gel à 7 °C** (hystérésis 1 °C, et Hors-gel si la sonde est KO, par défaut) ou **Hors-gel** direct. Badge 🏖️ Vacances dans la carte Lovelace. Priorités : **Vacances > Fenêtre ouverte > Absence > Calendrier**.
- **Fenêtre ouverte** : **Arrêt** par défaut pour les nouvelles installations (les installations existantes conservent leur réglage actuel sans migration).
- **Absence** : prise en charge des entités `person` et `group` en plus du capteur de présence, et délai réglable avant de considérer la maison vide (`away_delay`, en minutes).
- **Ordres Confort-1 / Confort-2 non supportés par le relais** : repli automatique vers **Confort** (toujours régulé à la consigne du preset), avec attributs `ordre_non_supporte` / `repli_ordre`, réparation Home Assistant et alerte dans la carte.
- **Diagnostic et documentation** : nouvel attribut `motif_ordre` sur le central et chaque pièce (`vacances`, `fenetre`, `absence`, `calendrier_inactif`, `calendrier_actif`, `manuel`...), et documentation sur le rôle du thermostat interne des radiateurs et de l'abaissement Éco.

## 3.2.1

- Hors-gel : une chauffe pour maintenir le hors-gel (autour de 7,5 °C) n'est plus signalée comme « le radiateur n'obéit pas au fil pilote » et ne force plus l'arrêt. L'alerte reste si la pièce est nettement au-dessus de la consigne hors-gel. Le mode Arrêt est inchangé. Voir l'issue #107.

## 3.2.0

- Carte Lovelace multi-bâtiments : un onglet par bâtiment, le total « Toutes dépendances » du jour, et l'option `batiment` (liste déroulante dans l'éditeur visuel) pour n'afficher qu'un bâtiment. La découverte passe par le registre HA (clés de traduction, appareils), sans dépendre des entity_id. Rendu inchangé avec un seul bâtiment. Nouveaux attributs `batiment` et `central_entry_id` sur les thermostats et les radiateurs. Le JS est rechargé dès que son contenu change (empreinte dans `?v=`). Correctif : la carte ne plante plus quand seules des sondes ont une pile (aucun détecteur de fenêtre).
- Multi-bâtiments (refonte en 3 étapes) : entrée « Bâtiment » distincte (un nom unique), puis « Thermostat » (au plus un par bâtiment, il porte tous les réglages du bâtiment), puis « Radiateur » (seulement dans un bâtiment qui a un thermostat) ; menu Bâtiment / Thermostat / Radiateur ; migration automatique (un bâtiment créé par thermostat existant, nommé comme lui, aucun identifiant ni historique modifié) ; le renommage se fait désormais sur l'entrée bâtiment ; déplacer un thermostat de bâtiment emmène ses radiateurs ; suppression d'un bâtiment ou d'un thermostat non vide : rien n'est supprimé en cascade, une réparation explique comment rattacher les éléments restants.
- Multi-bâtiments (partie B) : l'ajout propose « Nouveau bâtiment (thermostat central) » ou « Nouvelle pièce » ; chaque nouveau bâtiment a ses propres identifiants (le thermostat existant reste identique) ; champ « Bâtiment » dans le formulaire d'une pièce (affiché à partir de deux bâtiments), modifiable en reconfiguration et en options.
- Multi-bâtiments : renommer un bâtiment depuis sa reconfiguration ou ses options (titre et nom de l'appareil mis à jour, identifiants inchangés) ; refusé si un autre bâtiment porte déjà ce nom.
- Multi-bâtiments (préparation, partie A) : chaque pièce est rattachée à son thermostat central (migration automatique, aucun identifiant ni historique modifié) ; réglages, saison, sécurité, notifications, fenêtres et statistiques par bâtiment ; nouveaux capteurs « toutes dépendances » (consommation et temps de chauffe, jour et total). Un seul bâtiment : comportement inchangé.

## 3.1.77

- README : bouton « Discuter sur Forum Domotique » et badge des étoiles GitHub.

## 3.1.76

- Alerte « radiateur n’obéit pas » : ignore une puissance revenue d’une coupure avec la même valeur (valeur figée), qui déclenchait de fausses surchauffes.

## 3.1.75

- Consommation maison (jour et totale) : utilise le compteur kWh réel de chaque radiateur quand il existe, au lieu de l’estimation (restait à 0 sans puissance renseignée).

- Carte : clic sur la ligne « Total » de la consommation du jour → historique de la consommation totale.

## 3.1.74

- Carte : fond rouge sur le bloc Chauffage Central quand un radiateur chauffe.
- Carte : clic sur une pièce de la légende « Températures des pièces » → historique de sa sonde ; clic sur une ligne « Consommation du jour » → historique de la consommation du jour.

## 3.1.73

- Thermostat central : affiche « Chauffe » dès qu’un radiateur de pièce chauffe (au lieu de « Inactif »).

## 3.1.72

- Notification « détecteur instable » : affiche le nom du détecteur au lieu de son entity_id, et supprime l’espace en trop après le nom de la pièce.

## 3.1.71

- Calendrier : suppression de deux branches mortes (« Off → Auto ») dans le calcul auto. Le calendrier ne pilote que le preset en mode Auto ; un Off manuel reste Off (nouveau test). Aucun changement de comportement.
- Quality Scale Platinum : typage strict (py.typed, mypy --strict sans erreur, étape mypy en CI) et badge Quality Scale dans le README et le wiki. Modifications de typage uniquement, aucun changement de régulation.

## 3.1.70

- Quality Scale Silver : les capteurs « Température pièce » et « Température centrale » passent indisponibles avec leur source, avec une seule ligne de journal à la perte et au retour. Les thermostats restent disponibles pour garder la sécurité Hors-gel. Aucun changement de régulation.
- .coverage n'est plus suivi par git.
- Quality Scale Gold : noms et icônes traduits (translation_key, icons.json), exception traduite pour un mode inconnu, reconfiguration (Paramètres → Appareils → Reconfigurer) du thermostat et des radiateurs. Les entity_id et noms visibles ne changent pas.
- Nouvelles installations : « Temperature Centrale » et « Temperature exterieure » désactivées par défaut (doublons) ; les installations existantes ne changent pas.

## 3.1.69

- Quality Scale Bronze : données par entrée dans entry.runtime_data (ElectricHeaterConfigEntry), entity.py commun (appareil central / radiateur) ; aucun changement de régulation.
- Statistiques : les capteurs « Temps de chauffe » et « Consommation » (estimée) retrouvent leur radiateur même s'ils démarrent avant lui (le temps de chauffe n'était plus compté jusqu'au redémarrage).
- Tests : 78 tests, couverture 95 % (config_flow.py 100 %).

## 3.1.68
- Tests automatisés pytest (27) lancés à chaque PR : config flow et options, régulation (hystérésis, sonde KO), central + pièce avec ordres fil pilote, diagnostics, réparations.
- Aucun changement de régulation.

## 3.1.67
- Réparations : alerte « Entité introuvable » si la sonde ou le select fil pilote configuré n'existe plus.
- Suppression manuelle des appareils obsolètes (le central actif reste protégé).
- Quality Scale : 29 faites, 12 à faire, 13 exemptées. Aucun changement de régulation.

## 3.1.66
- Diagnostics téléchargeables (configuration + états, service de notification masqué).
- `PARALLEL_UPDATES = 0` sur climate, sensor et binary_sensor.
- Wiki : page Référence (mise à jour des données, appareils compatibles, cas d'usage, limitations, suppression).
- Quality Scale : 27 règles faites, 14 à faire, 13 exemptées. Aucun changement de régulation.

## 3.1.65
- Ajout de `quality_scale.yaml` (54 règles Quality Scale : 20 faites, 21 à faire, 13 exemptées, chacune commentée) ; aucun niveau officiel revendiqué.
- Nettoyage : imports inutilisés retirés (`hysteresis.py`, `season.py`). Aucun changement de régulation.

## 3.1.64
- Journal d'Arrêt du central allégé : contexte (ctx/utilisateur/parent) + 3-5 appelants `custom_components` externes, en DEBUG ; WARNING court seulement si l'appelant est inconnu (fin de la pile de 40 cadres).
- Démarrage : délai de grâce de 120 s — une sonde ou un relais fil pilote encore `unknown`/indisponible ne fait plus passer les radiateurs en Hors-gel ; l'ordre est différé puis la sécurité s'applique seulement si l'indisponibilité persiste.

## 3.1.63
- Correctif : SyntaxError dans `history.py` (`replace` d'un antislash mal échappé) qui empêchait le chargement de toutes les entrées après la 3.1.62.

## 3.1.62
- Diagnostic : pile d'appels d'un Arrêt allongée (40 cadres) et élargie aux autres `custom_components` / scripts — le journal 3.1.61 s'arrêtait dans le moteur de services HA et masquait l'appelant.

## 3.1.61
- Manifeste : catégorie HACS `climate.thermostats_heating` (avertissement « no categories »).
- Diagnostic : journal WARNING enrichi quand le thermostat central passe en Arrêt (`async_set_hvac_mode`) — contexte Home Assistant (id, parent, utilisateur), correspondance automatisation/script, pile d'appels. Aucun changement de régulation.


## 3.1.60
- Correctif : résolution du thermostat central via le registre d'entités (`climate.electric_heater_electric_heater_central` etc.) — `get_central_state` / écouteurs ne dépendent plus de l'id figé.
- Correctif : `apply_fil_pilote` **refuse** d'envoyer `climate.set_hvac_mode` sur le thermostat virtuel central (évite un Off « par système » si un radiateur pointe par erreur sur le central).
- Correctif : `resolve_who` reconnaît le contexte parent de l'intégration → « intégration » au lieu de « système ».
- Carte : badge calendrier aligné sur `climate.calendar_active` (« Créneau calendrier actif / Hors créneau »).
- Fenêtres : réabonnement automatique si les entity_id des détecteurs changent.


## 3.1.59
- **Saison de chauffe automatique** (options du thermostat central) :
  - `saison_chauffe_active` (oui par défaut)
  - `debut_saison` / `fin_saison` (MM-JJ, défaut **10-15** → **04-15**)
  - `capteur_temperature_exterieure` (sensor ou weather, optionnel) + `seuil_exterieur` (16 °C) : moyenne 24 h, hystérésis 1 °C, confirmation 6 h (anti-flap)
- **Hors saison** (hors période ou extérieur trop chaud) : fil pilote de toutes les pièces → **Arrêt** ; le central passe en Off avec attributs `hors_saison` / `raison_hors_saison` (flag interne, pas un Off manuel). Le calendrier est ignoré. Reprise **Auto** au retour en saison.
- **Off manuel** (utilisateur / automatisation) : conservé, pas de reprise auto.
- Sécurité hors saison : si une pièce < 7 °C → **Hors-gel** au lieu d'Arrêt.
- Historique « par saison (…) » ; binary_sensor **« Saison de chauffe »** sur le central ; badge **🍂 Hors saison** sur la carte.

## 3.1.58
- **Correctif : thermostat qui « s'éteint » hors calendrier.** Cause : quand le calendrier est inactif, le code faisait `self._preset_mode = self._calendar_off_mode` ; si ce mode était « Arrêt » (choix possible avant), le preset passait à Off puis `_update_hvac_action` affichait le thermostat comme éteint (`hvac_action=off`). Comportement attendu : hors calendrier → **Eco** (réglable), jamais HVAC Off du central ; calendrier actif → régulation Confort.
- Option **« Mode hors calendrier »** (`calendar_off_mode`) : Eco par défaut ; choix Eco / Hors-gel / Confort / Confort-1 / Confort-2 (Arrêt retiré). Un ancien réglage Arrêt est migré automatiquement en Eco.
- Historique : changements dus au calendrier notés « par calendrier (inactif → Eco) » / « par calendrier (actif) ».
- Si le HVAC était passé en Off à cause de l'ancien comportement, le retour du calendrier (ou un passage hors calendrier) le remet en Auto.

## 3.1.57
- **Correctif critique (thread-safety)** : le délai « fenêtre ouverte » des radiateurs n'était pas marqué `@callback`. Home Assistant l'exécutait hors de la boucle d'événements → avertissement `async_write_ha_state from a thread` et **corruption possible de l'état** (thermostat central qui passe en Off tout seul). Les deux délais fenêtre (central + radiateurs) sont maintenant `@callback`.
- **Cause probable du Off spontané** : cette course critique. Les sécurités (surchauffe) n'éteignent **jamais** le HVAC du central — seulement l'ordre fil pilote de la pièce. Le calendrier / présence changent le preset, pas le mode Off du thermostat.
- Journal : passage en Off du central (mode ou preset Arrêt) loggé en WARNING avec l'auteur ; restauration au démarrage historisée « intégration (restauration au démarrage → off/auto/heat) ».
- `device_link.py` : `async_get_device` remplacé par `async_get_device_by_identifier` (repli `async_get_devices` / ancienne API).

## 3.1.56
- Carte : corrige le retour en haut de page en faisant défiler (appli mobile). La carte réécrivait tout son contenu à chaque mise à jour d'une entité (graphique, listes…), ce qui faisait varier sa hauteur et réinitialisait le défilement. Désormais : structure construite une seule fois, seuls les blocs dont le contenu change sont mis à jour, graphique conservé pendant le rechargement de l'historique, rendu limité à une fois toutes les 3 s, cartes thermostat / tuiles conservées (seul `hass` est transmis), taille de carte fixe.

## 3.1.55
- Historique : quand la raison change sans changement d'ordre (fenêtre ouverte / fermée, absence…), une nouvelle décision est enregistrée (réévaluation toutes les 60 s en plus des événements fenêtre). « Fenêtre ouverte » est prioritaire et la décision affiche la consigne effective (ex. Hors-gel 11,6 °C) — corrige « Arrêt · au-dessus consigne » qui restait affiché fenêtre ouverte.
- Carte, liste des radiateurs : consigne en **rouge** avec 🪟 et info-bulle « Fenêtre ouverte → Hors-gel » quand la fenêtre est ouverte ; en rouge aussi si la consigne est Eco / Hors-gel imposée, et 🔥 en cas d'alerte surchauffe.

## 3.1.54 — Sécurités
- **Consigne max de sécurité** (`consigne_max_securite`, 23 °C par défaut, 15–30) : consigne du central et des radiateurs plafonnée (curseur limité, consigne demandée au-dessus ramenée à la limite, régulation toujours plafonnée). Noté dans l'historique « Consigne limitée (sécurité) · par … ».
- **Surchauffe** : si une pièce dépasse consigne + `marge_surchauffe` (2 °C par défaut) pendant que le radiateur chauffe, ou si un radiateur consomme > 10 W alors que l'ordre est Arrêt / Hors-gel, pendant plus de 3 min → **Arrêt forcé**, historique (`surchauffe` / `radiateur_desobeit`), événement `electric_heater_alerte`, notification persistante + services notify configurés (au plus une fois toutes les 30 min par pièce). Fin automatique quand tout redevient normal.
- **Détecteur fenêtre instable** : si un détecteur passe ≥ `seuil_detecteur_instable` fois (5 par défaut) en Indisponible en 1 h → alerte, notification (au plus toutes les 6 h), historique ; fin après 1 h stable.
- Nouveaux binary_sensor (classe Problème) : « Alerte surchauffe » et « Détecteur fenêtre instable » par pièce + les mêmes sur le thermostat central (toutes pièces).
- Carte : ces alertes s'affichent dans le bloc Alertes.
- Réglages dans les options du thermostat central (libellés français). Les notifications utilisent les « Services notify » déjà configurés.

## 3.1.53
- Nouveau capteur diagnostic **« Dernière décision »** sur l'appareil du thermostat central : dernière décision toutes pièces confondues, ex. « Salon · Arrêt · au-dessus consigne · 22,5/20,6 °C · 0 W ». Attributs `piece`, `raison`, `ordre`, `temperature`, `consigne`, `puissance_w`, `heure`, `par_piece` (dernière décision de chaque pièce), `historique` (50 dernières, toutes pièces, conservées au redémarrage). Visible dans l'onglet Activité du central.

## 3.1.52
- Nouveau capteur diagnostic **« Dernier changement »** sur l'appareil du thermostat central : ex. « Consigne 20,6→29,9 °C · par Xavier » (aussi mode et preset). Attributs `type`, `ancien`, `nouveau`, `par`, `heure`, `historique` (50 derniers, conservés au redémarrage). Visible dans l'onglet **Activité** du central.
- Correctif : en 3.1.49 l'auteur d'un changement du central n'était stocké que dans un attribut du thermostat — rien n'apparaissait dans Activité. Les changements sont maintenant historisés et publiés par ce capteur.
- Radiateurs : le capteur « Dernière décision » a un attribut `dernier_changement` (la décision de régulation qui suit un changement ne masque plus l'auteur).

## 3.1.51
- Carte Lovelace : chaque section est maintenant dans son **propre bloc** (cadre séparé avec titre, espacement, comme une pile verticale) : en-tête/badges/alertes, Radiateurs, Températures des pièces, Détecteurs de fenêtre, Piles des sondes, Consommation du jour — en plus du thermostat et des courbes de puissance. Les options `afficher_*` fonctionnent comme avant.

## 3.1.50
- Carte Lovelace « Chauffage Fil Pilote » : deux nouvelles sections réglables dans l'éditeur visuel (activées par défaut) :
  - `afficher_thermostat` : carte thermostat native HA (modes + presets en liste déroulante) ; entité via `thermostat_entite` (vide = thermostat central détecté).
  - `afficher_courbes_puissance` : grille de tuiles avec courbe de puissance par radiateur (détection auto `sensor.radiateur_*_power` / capteurs W « radiateur »), **rouge** au-dessus de `seuil_puissance` (5 W par défaut), **vert** sinon — sans card_mod. Options `colonnes` (2), `puissances` (liste forcée), `puissances_masquees` (à masquer).
- Correctif : numéro de version de la carte (cache navigateur) resté à 3.1.44 ; aligné sur la version de l'intégration.

## 3.1.49
- Nouveau : **qui change le thermostat**. Chaque changement de consigne, de mode ou de preset (thermostat central ou radiateur) est noté dans l'historique avec `par` (nom de l'utilisateur HA, automatisation « nom », script, « thermostat central (Xavier) », « système »), `ancien` et `nouveau`. Raisons : `changement_consigne`, `changement_mode`, `changement_preset`.
- Capteur « Dernière décision » : ex. « Consigne 20,6→22 °C · par Xavier », « Fil pilote changé en Confort · par automatisation « Matin » ».
- Attribut `dernier_changement_par` sur le thermostat central et chaque radiateur (`dernier_changement` en plus sur le central).
- Changement du relais fil pilote hors intégration : l'auteur est indiqué.
- Les ordres envoyés par l'intégration portent leur propre contexte : le journal HA les attribue correctement et ils ne sont plus confondus avec un changement externe.

## 3.1.48
- Nouveau capteur diagnostic par radiateur **« Dernière décision »** (`sensor.<pièce>_derniere_decision`, même appareil que le radiateur) : état lisible, ex. « Arrêt · au-dessus consigne · 24,1/20,6 °C · 0 W ». Attributs : `raison`, `temperature`, `consigne`, `ordre`, `ordre_precedent`, `puissance_w`, `heure`, `historique` (20 dernières). Mis à jour à chaque décision → visible dans l'onglet **Activité** de l'appareil.
- Raisons traduites en français.
- Détecteur fenêtre qui clignote en Indisponible : noté une seule fois dans l'historique (plus de spam).

## 3.1.47
- Nouveau : historique des décisions par radiateur (200 dernières, sauvegardé dans `.storage/electric_heater.history_<id>`, conservé au redémarrage). Chaque entrée : heure, température, consigne, hystérésis, ordre précédent / nouveau, raison (`below_target`, `above_target`, `hysteresis_keep`, `window_open`, `window_unavailable_keep`, `absence`, `sensor_ko`, `no_target_safe_off`, `off_mode`, `startup…`, `external_change`, `radiator_not_obeying`), puissance mesurée (W). Attributs du radiateur : `historique` (20 dernières), `derniere_decision`, `radiateur_desobeit`. Journal HA en INFO (`custom_components.electric_heater`).
- Détection : relais fil pilote changé par autre chose que l'intégration ; radiateur qui consomme > 10 W alors que l'ordre est Arrêt / Hors-gel.
- Sécurité (cause probable de la surchauffe) : sans température ou sans consigne valide (vide ou 0), la régulation envoyait l'ordre de base **Confort** ; elle envoie désormais **Arrêt**. La régulation utilise la consigne effective (central / preset) au lieu d'une consigne interne parfois vide.
- Redémarrage HA : pendant 2 min, aucun Confort tant que température ET consigne valides ne sont pas connues (Arrêt, raison `startup_wait_valid_data`).

## 3.1.44
- Correctif : consigne des radiateurs vide (carte « xx° / 0.0° ») depuis 3.1.43. La consigne exposée (`temperature` / `native_target_temperature`) retombe désormais sur la consigne du thermostat central (suivi) ou du preset si la consigne interne n'est pas encore connue ; l'initialisation d'un radiateur ne s'arrête plus si une étape échoue. / Fix empty room target temperature.
- Carte : une consigne absente s'affiche « – » au lieu de « 0.0 ». / Card shows – for missing target.

## 3.1.43
- Compatibilité HA 2027 : thermostats central/radiateurs passent à l'API climate `native_*` (`_attr_native_temperature_unit`, `native_current_temperature`, `native_target_temperature`) — fin des avertissements (retrait en 2027.11), anciennes versions HA toujours supportées. / Climate native_* API.
- Lien appareils radiateurs → thermostat central via `via_device_id` au lieu de `via_device` (déprécié, retrait 2027.8) — climate, sensor, binary_sensor, stats. / via_device_id.
- Radiateurs : mise à jour d'état allégée (détection fenêtres de la pièce et compteur d'énergie mis en cache 60 s au lieu d'un scan complet des registres à chaque écriture) — corrige « Updating state … took 1.1 s ». / Faster state updates.

## 3.1.42
- Carte Lovelace réglable avec éditeur visuel : titre, thermostat central, choix des radiateurs, sections affichables (en-tête, badges, alertes, radiateurs, graphique, fenêtres, piles sondes, consommation), durée du graphique, détecteurs. / Configurable card with visual editor.

## 3.1.41
- Détecteurs fenêtre : resynchro toutes les 60 s (relance des capteurs indisponibles + réévaluation) ; un détecteur brièvement Indisponible garde son dernier état connu 15 min au lieu d'être compté fermé ; la carte affiche « Ouvert/Fermé · 📶? » au lieu de « Indisponible » pendant ce délai. / Window sensors: 60 s resync, last known state kept 15 min when unavailable.

## 3.1.40
- Fenêtre ouverte → Hors-gel (Eco retiré des choix ; un ancien réglage Eco bascule automatiquement en Hors-gel). / Open window → Frost protection (Eco option removed, migrated).

## 3.1.39
- Au-dessus de la consigne : Arrêt (par défaut) au lieu d'Eco. Eco est réservé à l'absence / fenêtre ouverte. L'ancien réglage « Eco » est migré automatiquement en Arrêt. / Above setpoint: Off instead of Eco; Eco only when away or window open.

## 3.1.38

- docs: badge Downloads cumulés

## 3.1.38

- docs: badge Downloads cumulés

## 3.1.37 — 2026-10-30

- **Release de soumission HACS** : versions alignées (manifest, `VERSION`, tag), validations HACS + Hassfest passées avant la release. Aucun changement fonctionnel.

## 3.1.36 — 2026-10-30

- **docs : images visibles dans HACS** — les images du README (FR/EN), des exemples et du wiki utilisent des URL absolues (`raw.githubusercontent.com`) : les chemins relatifs ne s'affichaient pas dans le détail HACS. Logo ajouté en tête du README. Aucun changement de code.

## 3.1.35 — 2026-10-30

- **Conso du jour depuis les compteurs réels** : nouveau capteur par radiateur `Consommation compteur aujourd'hui` (kWh, remis à zéro à minuit) calculé depuis le compteur lié (ex. `sensor.radiateur_papa_energy`), et total maison `Consommation compteurs aujourd'hui` (détail `par_radiateur`). Gère la remise à zéro d'un compteur et le redémarrage de HA.
- **Carte** : la conso du jour par radiateur et le total utilisent le compteur réel (🔌) quand il existe, sinon l'estimation (≈ temps × puissance).

## 3.1.34 — 2026-10-30

- **Notifications vers plusieurs téléphones** : le champ « Services notify en plus » accepte plusieurs services (ex. `notify.mobile_app_maman` + `notify.mobile_app_papa`). Chaque alerte part vers tous. L'ancienne valeur unique est reprise automatiquement.

## 3.1.33 — 2026-10-30

- **Carte** : pastille « Calendrier chauffage actif / inactif » à côté de « Sondes OK » (capteur `Calendrier chauffage activé`, option `calendrier` pour forcer l'entité).
- **Carte** : section « Consommation du jour par radiateur » sous les piles des sondes (temps de chauffe + kWh estimés) avec ligne Total.

## 3.1.32 — 2026-10-30

- **Carte : graphique unique** des courbes de température de toutes les pièces / radiateurs (historique HA, 24 h par défaut, une couleur par radiateur, légende). Options `graphique: false` pour le masquer, `heures: 48` pour changer la durée. Rafraîchi toutes les 10 min.

## 3.1.31 — 2026-10-30

- **Statistiques de chauffe** (statistiques long terme HA) par radiateur : `Temps de chauffe aujourd'hui` / `total` (h) et `Consommation aujourd'hui` / `totale` (kWh estimés = temps de chauffe × puissance).
- **Global maison** sur le thermostat central : temps de chauffe et consommation (jour / total), détail `par_radiateur`.
- **Nouvelle option radiateur** « Puissance du radiateur (W) » (0 = consommation non suivie). Les capteurs kWh sont utilisables dans le tableau Énergie.
- **Compteurs réels auto-liés** : un `sensor.*_energy` (kWh) sur le même appareil que le relais, ou dans la même pièce HA (ex. `sensor.radiateur_papa_energy`, Chambre parental), est lié au radiateur (attribut `energy_sensor`). Champ optionnel « Compteur d'énergie » dans **Configurer** du radiateur pour le choisir (vide = auto). Somme globale : `Consommation radiateurs (compteurs)` (kWh, total_increasing, détail `par_radiateur`).
- **Carte** : temps de chauffe et kWh du jour sous chaque radiateur + kWh du compteur réel, pastilles globales (estimé du jour + total compteurs).

## 3.1.30 — 2026-10-30

- **Notification « système opérationnel »** après la grâce de démarrage (3 min), avec le résumé des problèmes en cours (sondes KO, fenêtres ouvertes), puis les alertes habituelles.
- **Fenêtre ouverte + personne à la maison** : notification si une fenêtre reste ouverte alors que Présents = 0 (après 2 min), « OK » quand c'est réglé.
- **Nouveau capteur** `binary_sensor` « Calendrier chauffage activé » : allumé quand le thermostat est en Auto ET que le calendrier est actif.

## 3.1.29 — 2026-10-30

- **Fix fenêtre ignorée** : un détecteur porte/fenêtre rangé dans la même pièce HA qu'un radiateur (ex. « Détecteur fenêtre papa » dans Chambre parentale) est maintenant pris en compte par la régulation, même s'il n'est pas (ou mal) renseigné dans Configurer. Le radiateur passe en mode fenêtre (Hors-gel) après le délai, comme ce que la carte affichait déjà.
- **Carte** : le badge « Fenêtres fermées » compte aussi l'état réel des détecteurs listés (plus de badge « fermées » avec un détecteur « Ouvert »).

## 3.1.28 — 2026-10-30

- **HACS** : workflow CI HACS + Hassfest, `manifest.json` (nom accentué) aligné sur `hacs.json`, version = `VERSION` = tag.
- **Traductions** : `strings.json`, `translations/en.json` et `translations/fr.json` ont exactement les mêmes clés (clés `comfort_-1/-2` invalides pour hassfest retirées de fr.json).
- **Docs FR / EN** : `README.en.md` + pages Wiki anglaises (`*-EN`), liens de langue et barre latérale bilingue.

## 3.1.27 — 2026-10-30

- **docs : Licence README** — licence MIT au nom de l'auteur (XAV59213) uniquement, avec son bouton Buy Me a Coffee. Aucun changement de code.

## 3.1.26 — 2026-10-30

- **docs : Licence README** — section Licence (MIT) avec remerciements à @gvigroux (projet d'origine) et boutons Buy Me a Coffee (xav59213, gvigroux). Aucun changement de code.

## 3.1.25 — 2026-10-30

- **Documentation** : section Licence (MIT) et remerciements à @gvigroux (projet d'origine) dans le README ; wiki du dépôt mis à jour (carte, notifications, options, régulation, dépannage). Aucun changement de code.

## 3.1.24 — 2026-10-30

- **Documentation** : README mis à jour avec la carte native « Chauffage Fil Pilote » et des captures (carte, configuration du thermostat). Capture de la carte aussi dans `examples/lovelace/README.md`. Aucun changement de code.

## 3.1.23 — 2026-10-30

- **Carte : détecteur du salon** : sont aussi ajoutés les `binary_sensor` fenêtre / porte / ouverture dont le nom contient la pièce d'un radiateur (zone Home Assistant, ou salon, séjour, cuisine, entrée, bureau…), même s'ils ne sont pas rangés dans la bonne zone.
- **Correctif : les détecteurs configurés sur un radiateur (Configurer) sont toujours listés**. Ils étaient lus seulement dans les données initiales de la pièce et pas dans ses options (cas du détecteur du salon). Les radiateurs exposent maintenant l'attribut `window_sensors`, que la carte lit directement ; capteurs « État fenêtre » et « Sécurité Fenêtre » corrigés de la même façon.
- Chaque détecteur affiche sa pièce Home Assistant à côté du nom (ex. « Détecteur baie vitrée · Salon »).

## 3.1.22 — 2026-10-30

- **Carte : détecteurs de la même pièce** : en plus des détecteurs configurés, la carte affiche les `binary_sensor` fenêtre / porte / ouverture situés dans la même pièce Home Assistant (zone de l'entité ou de son appareil) qu'un radiateur ou que le thermostat central — ex. détecteur fenêtre papa, salon. Les capteurs batterie, sabotage, problème et ceux de l'intégration sont ignorés.

## 3.1.21 — 2026-10-30

- **Carte : tous les détecteurs de fenêtre** (thermostat central et chaque radiateur) sont affichés. La déduplication de la 3.1.19 masquait à tort des détecteurs sans pile trouvée dont le nom ressemblait partiellement à un autre (fenetre_papa, fenetre_cuisine…). Elle ne fusionne plus que le même appareil, le même capteur de batterie ou exactement le même nom (hors « Détecteur » et suffixes techniques).

## 3.1.20 — 2026-10-30

- **Carte : état de chaque détecteur de fenêtre** : la section devient « Détecteurs de fenêtre (état et pile) » et affiche pour chaque détecteur un badge **Ouvert** / **Fermé** / Indisponible, à côté du pourcentage de pile (et « Pile faible » le cas échéant). Un clic ouvre la fiche du détecteur.

## 3.1.19 — 2026-10-30

- **Carte : plus de doublons « Pile ? »** (ex. `binary_sensor.baie_vitree`, `fenetre_papa`) : les piles sont dédupliquées par appareil, capteur batterie et nom de base ; une entité inexistante (ancien entity_id) est ignorée ; une ligne « Pile ? » n'est plus affichée si le même détecteur a déjà son pourcentage.

## 3.1.18 — 2026-10-30

- **Plus de fausses alertes au redémarrage** : les notifications sonde / pile attendent 3 minutes après le démarrage de Home Assistant (le temps que Zigbee / MQTT chargent les entités), puis une sonde ou une pile doit rester KO 2 minutes avant d'alerter.
- **Notification « OK »** : quand une sonde de température revient (ou qu'une pile de détecteur de fenêtre n'est plus faible) après une alerte, une notification « ✅ … OK » est envoyée et l'alerte est retirée.

## 3.1.17 — 2026-10-30

- **Correctif carte « Piles des détecteurs de fenêtre »** : des morceaux de configuration brute (`'window_sensors': …`, `{'fil_pilote_select': …}`) apparaissaient avec « Pile ? ». La lecture des détecteurs de fenêtre ne garde plus que de vrais entity_id (binary_sensor, sensor, input_boolean, cover), extrait la liste d'une configuration enregistrée sous forme de dict ou de texte, et supprime les doublons. Même nettoyage à l'enregistrement du formulaire et dans la carte.

## 3.1.16 — 2026-10-30

- **Carte : toutes les piles des détecteurs de fenêtre** (thermostat central et toutes les pièces). La batterie est trouvée via l'appareil, à défaut par le nom (`sensor.<détecteur>_battery`) ou l'attribut `battery` ; un détecteur sans batterie trouvée s'affiche « Pile ? » au lieu d'être masqué.
- **Carte : nouvelle section « Piles des sondes de température »** (sonde de chaque radiateur), avec % et « Pile faible » à 20 % ou moins. La pastille résumé compte toutes les piles faibles.
- **Présents** : les entités person d'appareils au nom collé (ipadpapa, tablettep…) sont reconnues et masquées, dans le capteur comme dans la carte. Les personnes cochées dans « Personnes suivies » restent prioritaires.

## 3.1.15 — 2026-10-30

- **Service notify en liste déroulante** : le champ « Service notify en plus » propose les services `notify.*` existants, applications mobiles (`mobile_app_…`) en premier. Saisie libre toujours possible.
- Rappel : les consignes du formulaire sont arrondies à 0,1 °C depuis la 3.1.14 (mettre à jour puis redémarrer Home Assistant et recharger l'application pour ne plus voir 20,199999…).

## 3.1.14 — 2026-10-30

- **Correctif « Temperature Confort 20,199999999999998 »** : les champs de température du formulaire n'imposent plus de pas de 0,1 côté navigateur (le calcul par pas produisait ces valeurs). L'arrondi à 0,1 °C est fait par l'intégration, en décimal exact, sur toutes les consignes (Confort, -1, -2, Eco, Hors-gel, min, max) et l'hystérésis : valeurs affichées, saisie et thermostat.
- Au démarrage, les consignes déjà enregistrées avec des décimales parasites sont nettoyées automatiquement.

## 3.1.13 — 2026-10-30

- **Correctif consignes « 11.600000000000001 » / « Value … is too large »** : toutes les consignes sont arrondies à 0,1 °C (lecture, réglage depuis le thermostat, enregistrement de la configuration).
- Formulaire de configuration : valeurs par défaut arrondies et ramenées dans les bornes du champ ; la température Hors-gel accepte maintenant jusqu'à 15 °C (au lieu de 10 °C).

## 3.1.12 — 2026-10-30

- **Correctif configuration du thermostat** : la validation échouait avec « value must be one of [binary_sensor…] ». Le sélecteur des fenêtres accepte maintenant toujours les détecteurs déjà configurés (même renommés ou hors filtre). Le champ « Personnes suivies » reste un sélecteur de `person` distinct.
- À la création du thermostat central, les personnes suivies, le service notify, l'ordre au-dessus de la consigne, l'hystérésis, les délais et l'option notifications sont bien enregistrés.

## 3.1.11 — 2026-10-30

- **Choix des personnes** : nouveau sélecteur multiple « Personnes suivies » dans la configuration du thermostat central (Configurer). On y coche les vraies personnes (Papa, Maman, Xavier…) ; le capteur `Présents` et la carte n'affichent qu'elles.
- **Appareils exclus** : les entités `person` qui sont des appareils ou la maison (Tablette, iPad, iPhone, téléphone, mqtt, MAISON, voiture…) ne sont plus proposées dans le sélecteur ni comptées comme présentes. Sans choix, la détection automatique les ignore aussi.

## 3.1.10 — 2026-10-30

- **Correctif fenêtre affichée « Fermée » alors qu'elle est ouverte** : l'attribut `fenetre` des thermostats ne passait à « Ouverte » qu'après le délai de coupure (45 s par défaut). Il suit maintenant la détection immédiate (nouvel attribut `fenetre_detectee`) ; la coupure du chauffage garde son délai. La carte affiche l'icône fenêtre dès la détection.
- Détecteurs de fenêtre : états `ouvert` / `ouverte` / `fermé` / `fermée` et attribut `contact` (Zigbee2MQTT) reconnus. Le capteur « État fenêtre » affiche « Indisponible » si tous les détecteurs sont indisponibles, au lieu de « Fermée ».
- **Notifications Home Assistant** (activées par défaut, désactivables dans les options du thermostat central) :
  - sonde de température de pièce KO : « remplacer la pile de la sonde » ;
  - pile d'un détecteur de fenêtre faible (20 % ou moins) ;
  - fenêtre ouverte, une seule notification une fois l'ouverture confirmée après le délai configuré.
  Une notification par problème, retirée automatiquement au retour à la normale. Option : service `notify` supplémentaire (ex. application mobile).

## 3.1.9 — 2026-10-30

- **Piles des détecteurs de fenêtre** sur la carte « Chauffage Fil Pilote » : pour chaque détecteur de fenêtre configuré, le capteur batterie du même appareil est trouvé automatiquement (pourcentage ou alerte batterie). Affichage du % et d'un badge « Pile faible » à 20 % ou moins, plus une pastille résumé « N piles fenêtre faibles » / « Piles fenêtres OK ». Option de repli `detecteurs_fenetre`.
- **Présents** : l'entité `person` « MAISON » (qui représente la maison, pas une personne) n'apparaît plus dans les prénoms. Option carte `exclure_personnes` pour en masquer d'autres.

## 3.1.8 — 2026-10-30

- **Présents avec les prénoms** : la carte « Chauffage Fil Pilote » affiche une pastille par personne à la maison (nom des entités `person.*` à l'état « home », ex. Papa, Maman, Xavier, Anais), en plus du compte. Clic sur un prénom = fiche de la personne.
- Capteur `Présents` : nouveaux attributs `personnes` (liste) et `noms` (texte), mis à jour à chaque arrivée / départ.

## 3.1.7 — 2026-10-30

- **Carte Lovelace native « Chauffage Fil Pilote »** (`type: custom:electric-heater-card`), livrée et chargée automatiquement par l'intégration : Tableau de bord → Ajouter une carte → « Chauffage Fil Pilote ».
- **Découverte automatique** : thermostat central, tous les radiateurs ajoutés (ordre fil pilote, température / consigne, fenêtre, sonde KO), fenêtres ouvertes, sondes KO / alerte pile et présents. Options manuelles uniquement en repli.
- Documentation : `examples/lovelace/README.md`.

## 3.1.6 — 2026-10-30

- **Capteurs résumé** sur le thermostat central :
  - `Fenêtres ouvertes` : nombre de fenêtres ouvertes, avec la liste (noms, entités, pièces) en attributs.
  - `Sondes KO` : nombre de sondes de pièce indisponibles, avec les pièces et sondes concernées.
  - `Alerte pile sonde` (binary_sensor, problème) : activé dès qu'une sonde est KO — « Remplacer la pile de la sonde ».
- Le capteur `Présents` existant reste inchangé et est repris dans la vue exemple.
- **Vue Lovelace** prête à coller : `examples/lovelace-statut-chauffage.yaml` (fenêtres ouvertes, alertes pile, présence, radiateurs).
- Traductions FR / EN des nouveaux capteurs.

## 3.1.5 — 2026-10-30

- **Ordre au-dessus de la consigne réglable** : nouvelle option du thermostat central pour choisir l'ordre fil pilote envoyé quand la pièce dépasse la consigne : Eco (par défaut, comportement inchangé), Hors-gel ou Arrêt.
- **Hystérésis et délais réglables** dans les options du thermostat central : hystérésis Confort (0,3 °C par défaut), délai avant coupure fenêtre ouverte (45 s), renvoi périodique de l'ordre fil pilote (10 min, pris en compte après redémarrage). Les valeurs par défaut reprennent les anciennes valeurs fixes.
- Traductions FR / EN des nouvelles options.

## 3.1.4 — 2026-10-30

- **Sonde de température KO = Hors-gel de sécurité** : si la sonde d'une pièce est indisponible, inconnue ou renvoie une valeur invalide (pile vide, perte radio…), le radiateur passe en Hors-gel au lieu de recevoir l'ordre de base (Confort).
- **Alerte pile** : nouveaux attributs `sonde_ko`, `alerte` (`pile_sonde`) et `message` (« remplacer la pile de la sonde ») sur le thermostat de la pièce, avec un avertissement dans les logs. Traductions FR / EN.
- Dès que la sonde revient, la régulation normale reprend automatiquement.

## 3.1.3 — 2026-10-30

- **Absence / Eco ne force plus Confort** : sous la consigne, l'ordre fil pilote ne remonte jamais au-dessus de l'ordre de base (un radiateur en Eco reste en Eco).
- **Hystérésis avec mémoire** : entre consigne − hystérésis et consigne, le dernier ordre envoyé est conservé, ce qui supprime le va-et-vient Confort / Eco autour de la consigne.
- **hvac_action cohérent** : l'état Chauffe / Inactif des radiateurs est déduit de l'ordre fil pilote réellement envoyé (Confort, −1, −2 = chauffe ; Eco, Hors-gel, Arrêt = inactif). Nouvel attribut `ordre_envoye`.

## 3.1.2 — 2026-10-30

- **Régulation au-dessus de la consigne** : quand la pièce dépasse la consigne, l'ordre fil pilote passe en Eco (non chauffant) au lieu de Confort −1, qui restait un ordre de chauffe via le thermostat interne du radiateur.
- En mode Chauffage (heat), la régulation par sonde s'applique aussi ; seule une fenêtre ouverte force l'ordre exact.
- Un changement de température de pièce renvoie toujours l'ordre fil pilote, y compris en mode heat.

## 3.1.1 — 2026-10-28

- **hassfest sans erreur** :
  - `manifest.json` : retrait de la clé `homeassistant` (non autorisée ; la version minimale 2025.1.0 reste dans `hacs.json`) et clés triées dans l'ordre attendu ;
  - traductions : retrait des clés non autorisées `config.entry_type` et `config.initiate_flow.reconfigure` ;
  - libellés des presets `comfort_-1` / `comfort_-2` : clés refusées par hassfest (`_-`). Les valeurs des presets ne changent **pas** (automatisations et relais intacts) ; les libellés « Confort -1 C » / « Confort -2 C » restent en français (`translations/fr.json`) mais sont retirés de `strings.json` et de l'anglais, où Home Assistant affiche donc la valeur brute `comfort_-1` / `comfort_-2`.
- **Traductions complètes** : `strings.json`, `translations/en.json` et `translations/fr.json` ont les mêmes clés (section des entités, descriptions des options) ; descriptions FR/EN du thermostat alignées sur le fonctionnement actuel (Hors-gel par défaut si calendrier inactif pour une nouvelle installation, mode fenêtre après 45 s).
- **Documentation** (README et wiki) : exemple Lovelace avec les vrais `entity_id` des radiateurs (`climate.salon_chauffage_salon`…), délai fenêtre de 45 s, réglage « Mode si une fenêtre est ouverte », radiateur réglé à la main et retour en Auto, renvoi des ordres aux relais ; la météo est indiquée comme simple affichage (elle ne change pas encore les ordres).

## 3.1.0 — 2026-10-28

- `release.yml` : tag obligatoire (plus de valeur par défaut figée 1.1.3), contrôle que le tag = `manifest.json` = `const.py` et que la release n'existe pas encore, notes générées automatiquement (fin du texte figé de la 1.1.3). Le job « Zip HACS » est conservé

### Hiver : sécurité et fiabilité du chauffage

- **Fenêtre refermée avant 45 s** : un radiateur pouvait rester éteint (l'ordre « Arrêt » partait dès qu'une sonde changeait pendant le délai, sans être annulé ensuite). Seul l'état confirmé de la fenêtre compte désormais, et l'ordre normal est renvoyé à la fermeture.
- **Abonnements libérés** : tous les écouteurs (thermostat, radiateurs, capteurs) sont libérés au rechargement ou au retrait. Avant, d'anciennes copies du thermostat continuaient d'envoyer des ordres périmés aux relais (18 ordres au lieu de 2 à l'ouverture d'une fenêtre, dont des « Confort » obsolètes). L'écoute globale de tous les changements d'état de Home Assistant est remplacée par un abonnement aux seuls capteurs fenêtre configurés.
- **Consigne sans rechargement** : changer une consigne ne recharge plus l'intégration (le thermostat relit simplement les consignes, y compris depuis « Configurer »).
- **Mode manuel maintenu en Auto** : un mode choisi à la main en Auto (ex. Hors-gel pour des vacances, Eco) est gardé jusqu'au prochain changement du calendrier ; la présence ne l'écrase plus. Il est conservé après un redémarrage, comme le mode du thermostat.
- **Hors-gel** :
  - nouveau réglage **« Mode si une fenêtre est ouverte »** : Hors-gel par défaut (ou Eco, Arrêt). Une fenêtre ouverte ne fait que baisser l'ordre : un radiateur à l'Arrêt reste à l'Arrêt ;
  - « Mode si calendrier inactif » : Hors-gel par défaut pour les **nouvelles** installations. Une installation existante garde le mode enregistré ;
  - calendrier indisponible : le dernier mode est gardé (Eco s'il n'est pas encore connu) au lieu de tout passer à l'Arrêt.
- **Relais** :
  - l'ordre attendu est renvoyé quand un relais revient après une coupure, et quand son état diffère de l'ordre attendu depuis 15 s (changé à la main, redémarré) ;
  - renvoi de l'ordre attendu toutes les 10 min ;
  - un ordre n'est envoyé que s'il change (moins de trafic Zigbee) ;
  - les ordres sont envoyés en attendant la réponse : un échec est écrit dans le journal (« Impossible d'appliquer le mode … ») et un relais indisponible est signalé une fois.
- **Radiateur réglé à la main** : changer le mode ou la consigne d'un radiateur le détache du thermostat ; le réglage est gardé (aussi après un redémarrage). Pour qu'il suive de nouveau le thermostat : le mettre en **Auto**, ou changer le mode du thermostat virtuel.
- Traductions FR/EN du nouveau réglage ; champs manquants ajoutés à la configuration en anglais ; README et wiki mis à jour.

## 3.0.3 — 2026-10-28

- Publication / HACS : chaque release GitHub joint désormais l'archive **`electric_heater.zip`** (contenu de `custom_components/electric_heater`, sans `__pycache__` ni `.pyc`). `hacs.json` passe en `"zip_release": true` / `"filename": "electric_heater.zip"` : HACS installe depuis ce zip et affiche un **compteur de téléchargements**. Nouveau workflow `release-zip.yaml` (release publiée à la main, lancement manuel, ou appelé par les workflows de release existants) qui vérifie que le tag correspond à la version de `manifest.json`. Aucun code de l'intégration modifié
- `hacs.json` : retrait des clés refusées par la validation HACS (`domains`, `iot_class`, `config_flow`, `persistent_directory: false`) et correction de `filename` (`electric_heater` → `electric_heater.zip`)

## 3.0.2 — 2026-09-02

Version alignée `manifest.json` + `const.py` + tag GitHub / HACS.

### Fonctionnement
- Consigne visible et réglable en **Auto**, envoyée aux radiateurs
- En **Chauffage** forcé : mode et consigne envoyés tels quels (plus de Confort -1 / Eco automatiques)
- Attributs `consigne`, `consigne_mode`, `consignes`
- Météo locale (`weather.*`) : ≥15 °C Confort -1, ≥18 °C Confort -2
- Fenêtres : délai 45 s, état Ouverte / Fermée
- Présence via le capteur choisi (Nombre famille home) → Eco si personne

### Interface
- Bouton **Ajouter un radiateur**
- **Configurer le thermostat** / **Configurer le radiateur**
- Wiki : Accueil, Configuration, Fonctionnement, Dépannage

### Correctifs depuis 3.0.1
- Wiki à jour
- Libellés d'ajout et de configuration
- Version affichée dans HA = tag de release
