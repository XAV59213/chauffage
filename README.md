# Chauffage Électrique Fil Pilote FR

<p align="center"><img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/custom_components/electric_heater/brand/logo.png" alt="Chauffage Électrique Fil Pilote FR" width="360"></p>

🇫🇷 Français · 🇬🇧 [English version](https://github.com/XAV59213/chauffage/blob/main/README.en.md)

Integration Home Assistant **100 % locale** pour les radiateurs electriques francais a **fil pilote**.

**NodOn SIN-4-FP-21 • Legrand • Delta Dore • sondes Zigbee • Zigbee2MQTT / ZHA • aucun cloud**

[![HACS Default](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz) [![Release](https://img.shields.io/github/v/release/XAV59213/chauffage?label=release)](https://github.com/XAV59213/chauffage/releases/latest) [![Hassfest](https://img.shields.io/github/actions/workflow/status/XAV59213/chauffage/validate.yml?branch=main&label=Hassfest&logo=github)](https://github.com/XAV59213/chauffage/actions/workflows/validate.yml) [![HACS validation](https://img.shields.io/github/actions/workflow/status/XAV59213/chauffage/validate.yml?branch=main&label=HACS%20validation&logo=github)](https://github.com/XAV59213/chauffage/actions/workflows/validate.yml) [![Quality Scale](https://img.shields.io/badge/Quality%20Scale-Platinum-E5E4E2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![Downloads](https://img.shields.io/github/downloads/XAV59213/chauffage/total.svg?label=Downloads)](https://github.com/XAV59213/chauffage/releases) [![Version](https://img.shields.io/github/v/release/XAV59213/chauffage?label=VERSION&color=blue)](https://github.com/XAV59213/chauffage/releases/latest) [![Home Assistant](https://img.shields.io/badge/HOME%20ASSISTANT-%3E%3D2025.1.0-41BDF5.svg)](https://www.home-assistant.io) [![GitHub Stars](https://img.shields.io/github/stars/XAV59213/chauffage?style=social)](https://github.com/XAV59213/chauffage/stargazers)

[![Discuter sur Forum Domotique](docs/badges/forum-domotique-badge-40.svg)](https://forumdomotique.com/forums/topic/596-chauffage-%C3%A9lectrique-fil-pilote-fr-enfin-une-int%C3%A9gration-qui-parle-fran%C3%A7ais/)
[![Découvre ma vitrine](docs/badges/vitrine-badge-40.svg)](https://xav59213.github.io/forumdomotique/)

📖 Présentation complète en français sur [la page Chauffage fil pilote de ma vitrine](https://xav59213.github.io/forumdomotique/sujets/596-chauffage-electrique-fil-pilote-fr-enfin-une-integration-qui-parle-francais/messages.html) · [toutes mes intégrations](https://xav59213.github.io/forumdomotique/mes-integrations/)

[![Buy Me A Coffee](https://img.buymeacoffee.com/button-api/?text=xav59213&emoji=&slug=xav59213&button_colour=5F7FFF&font_colour=ffffff&font_family=Cookie&outline_colour=000000&coffee_colour=FFDD00)](https://www.buymeacoffee.com/xav59213)

## Via HACS (recommandé)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=XAV59213&repository=chauffage&category=integration)

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=electric_heater)


**Wiki** : [Accueil](https://github.com/XAV59213/chauffage/blob/main/wiki/Home.md) · [Configuration](https://github.com/XAV59213/chauffage/blob/main/wiki/Configuration.md) · [Fonctionnement](https://github.com/XAV59213/chauffage/blob/main/wiki/Fonctionnement.md) · [Carte](https://github.com/XAV59213/chauffage/blob/main/wiki/Carte.md) · [Notifications](https://github.com/XAV59213/chauffage/blob/main/wiki/Notifications.md) · [Depannage](https://github.com/XAV59213/chauffage/blob/main/wiki/Depannage.md) · 🇬🇧 [Wiki EN](https://github.com/XAV59213/chauffage/blob/main/wiki/Home-EN.md)

---

## Principe

Le **thermostat principal est virtuel**. Home Assistant cree `climate.electric_heater_central`.

Il expose les **6 ordres fil pilote** et les envoie a tous les radiateurs equipes d'un relais.

| Mode fil pilote | Preset Home Assistant |
|---|---|
| Confort | `comfort` |
| Confort -1 C | `comfort_-1` |
| Confort -2 C | `comfort_-2` |
| Eco | `eco` |
| Hors-gel | `frost_protection` |
| Arret | `off` |

Chaque piece a sa **sonde**, son **relais** et éventuellement sa **fenetre**.

---

## Modes du thermostat

| Mode HVAC | Role |
|---|---|
| **Auto** | Calendrier, presence, fenetres. Consigne visible et reglable. |
| **Chauffage** | Mode + consigne envoyes tels quels aux radiateurs. |
| **Eteint** | Tous les radiateurs a l'arret. |

En **Auto** :

- calendrier **actif** → Confort (ou dernier Confort -1 / -2)
- calendrier **inactif** → mode configure (Hors-gel par defaut)
- calendrier **indisponible** → dernier mode garde
- **Nombre famille home** = 0 → Eco
- fenetre salon ouverte **plus de 45 s** → tous les radiateurs en mode fenetre (Hors-gel par defaut) ; refermee avant 45 s → rien ne change ; refermee apres → reprise immediate
- mode choisi a la main en Auto → garde jusqu'au prochain changement du calendrier (remettre le thermostat en Auto pour revenir au calendrier tout de suite)

La meteo (`weather.*`) est **affichee** (capteur Temperature exterieure) ; elle ne change pas encore les ordres.

---

## Fonctionnalites

- Thermostat virtuel, 6 modes fil pilote
- Consigne affichee / reglable en Auto, poussee vers les radiateurs
- Attributs `consigne`, `consigne_mode`, `consignes`
- Calendrier / planning pour l'Auto
- Presence = capteur choisi (Nombre famille home)
- Fenetre piece = ce radiateur ; ouvertures salon = tous les radiateurs (mode fenetre : Hors-gel par defaut)
- Mode si une fenetre est ouverte : Hors-gel (defaut), Eco ou Arret, dans **Configurer** ; une fenetre ne fait que baisser l'ordre
- Radiateur regle a la main (mode ou consigne) : garde, aussi apres un redemarrage ; il suit de nouveau le thermostat quand on le remet en **Auto** ou qu'on change le mode du thermostat
- Ordre envoye seulement s'il change ; renvoye au retour d'un relais, s'il differe depuis 15 s, et toutes les 10 min
- Delai 45 s avant le mode fenetre
- Meteo locale (`weather.*`) : temperature exterieure affichee
- Relais `select` (Zigbee2MQTT) ou `climate` (ZHA)

---

## Installation

### HACS (recommande)

1. Ouvrir **HACS**
2. Rechercher **Chauffage Electrique Fil Pilote FR**
3. Telecharger l'integration
4. Redemarrer Home Assistant
5. Ajouter l'integration dans **Parametres > Appareils et services**

### Installation manuelle

Copier `custom_components/electric_heater/` dans `config/custom_components/`, puis redemarrer.

Details : [wiki/Configuration.md](https://github.com/XAV59213/chauffage/blob/main/wiki/Configuration.md).

---

## Configuration rapide

1. Ajouter l'integration → thermostat virtuel (sonde, calendrier, presence, fenetres salon, meteo).
2. Ajouter l'integration **a nouveau** pour chaque radiateur (relais + sonde + fenetre piece).
3. Modifier plus tard via **Configurer**.

<p align="center">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/config-thermostat.jpg" alt="Configuration du thermostat virtuel" width="320">
</p>

<details>
<summary>Autres écrans de configuration</summary>

<p align="center">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/config-thermostat-2.jpg" alt="Configuration 2" width="240">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/config-thermostat-3.jpg" alt="Configuration 3" width="240">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/config-thermostat-4.jpg" alt="Configuration 4" width="240">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/config-thermostat-5.jpg" alt="Configuration 5" width="240">
</p>

</details>

---

## Carte Lovelace

Carte native livrée avec l'intégration : **Chauffage Fil Pilote**.

```yaml
type: custom:electric-heater-card
```

Tableau de bord → **Modifier** → **Ajouter une carte** → chercher **Chauffage Fil Pilote**.
Aucune option nécessaire : thermostat central, radiateurs, fenêtres (état + pile), sondes (pile), présents et alertes sont trouvés automatiquement.

<p align="center">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/carte-chauffage.jpg" alt="Carte Chauffage Fil Pilote" width="320">
</p>

Options, ressource manuelle et exemples : [examples/lovelace/README.md](https://github.com/XAV59213/chauffage/blob/main/examples/lovelace/README.md).

L'entity_id d'un radiateur = nom de la piece + « Chauffage » + nom de la piece (ex. piece « Salon » → `climate.salon_chauffage_salon`). Verifier dans **Parametres → Entites**.

---

## Depannage

Voir [wiki/Depannage.md](https://github.com/XAV59213/chauffage/blob/main/wiki/Depannage.md).

---

## Licence

MIT · © [XAV59213](https://github.com/XAV59213)

<a href="https://www.buymeacoffee.com/xav59213"><img src="https://img.buymeacoffee.com/button-api/?text=xav59213&emoji=&slug=xav59213&button_colour=5F7FFF&font_colour=ffffff&font_family=Cookie&outline_colour=000000&coffee_colour=FFDD00" /></a>

## Historique des décisions (3.1.47)
Chaque radiateur garde ses 200 dernières décisions (persistées). Voir **Outils de développement → États → climate.chauffage_<pièce>** : attributs `historique` (20 dernières), `derniere_decision`, `radiateur_desobeit`. Détails dans le journal HA en ajoutant :
```yaml
logger:
  logs:
    custom_components.electric_heater: info
```

**3.1.48 :** capteur diagnostic « Dernière décision » par radiateur (`sensor.<pièce>_derniere_decision`), visible dans l'onglet Activité de l'appareil, avec l'historique des 20 dernières décisions en attribut.

**3.1.49 :** l'historique indique **qui** a changé la consigne / le mode / le preset (utilisateur, automatisation, thermostat central, système) — attribut `dernier_changement_par` et capteur « Dernière décision » (ex. « Consigne 20,6→22 °C · par Xavier »).

**3.1.50 :** la carte intègre un thermostat natif et les courbes de puissance des radiateurs (rouge > seuil, vert sinon), le tout réglable dans l'éditeur visuel :
```yaml
type: custom:electric-heater-card
afficher_thermostat: true
thermostat_entite: climate.electric_heater_electric_heater_central   # optionnel
afficher_courbes_puissance: true
colonnes: 2
seuil_puissance: 5
puissances_masquees:
  - sensor.radiateur_salon_power
```

**3.1.51 :** la carte affiche chaque section dans un bloc séparé (thermostat, radiateurs, températures, fenêtres, piles, consommation, puissances) ; chaque bloc se masque avec son option `afficher_*`.

**3.1.52 :** capteur « Dernier changement » sur le thermostat central (qui a changé la consigne / le mode / le preset), visible dans l'onglet Activité.

**3.1.53 :** capteur « Dernière décision » aussi sur le thermostat central (toutes pièces, avec le détail par pièce).

### Sécurités (3.1.54)
Options du thermostat central : **Consigne maximale de sécurité** (23 °C), **Marge de surchauffe** (2 °C), **Détecteur fenêtre instable** (5 passages Indisponible / h). En surchauffe (ou radiateur qui consomme alors qu'il devrait être coupé) pendant 3 min : Arrêt forcé + notification. Capteurs « Alerte surchauffe » et « Détecteur fenêtre instable » par pièce et sur le central. Événement `electric_heater_alerte` utilisable dans vos automatisations.

**3.1.55 :** consigne en rouge (🪟 fenêtre ouverte, 🔥 surchauffe) dans la liste des radiateurs de la carte ; l'historique note le passage en « fenêtre ouverte ».

**3.1.56 :** correctif de la carte qui faisait remonter la page en haut sur mobile.

**3.1.57 :** correctif du thermostat qui passait en Off tout seul (délai fenêtre exécuté hors boucle HA) + API appareils à jour.

**3.1.58 :** hors calendrier → Eco (réglable), plus jamais Arrêt / Off du thermostat central.

### Saison de chauffe (3.1.59)
Coupure automatique hors saison (15/10 → 15/04 par défaut) et/ou si la température extérieure (moyenne 24 h) dépasse le seuil (16 °C). Hors saison = Arrêt fil pilote, thermostat en Off (reprise Auto au retour, sauf Off manuel). Options : `saison_chauffe_active`, `debut_saison`, `fin_saison`, `capteur_temperature_exterieure`, `seuil_exterieur`.

### Régulation Éco, thermostat interne, Mode Vacances et priorités

- **Thermostat interne du radiateur et abaissement Éco** : pour que l'intégration régule précisément grâce à la sonde de la pièce, il est conseillé de régler le thermostat interne de chaque radiateur **au maximum** (ou haut, par exemple 25–28 °C). Sans régulation de l'Éco, l'ordre fil pilote Éco suit l'abaissement interne du radiateur (souvent −3,5 °C sous son thermostat interne). L'option **Réguler Éco sur sa consigne** (`regulate_eco`, activée par défaut) envoie désormais **Éco** sous `consigne_eco - 0,5 °C` et **Arrêt** dès que la consigne Éco est atteinte, sans jamais remonter en Confort. Elle reste désactivable sur le thermostat central.
- **Mode Vacances (par bâtiment)** : chaque thermostat central dispose d'un interrupteur **Mode vacances** (avec date de fin facultative `AAAA-MM-JJ`) et d'un badge 🏖️ dans la carte. Par défaut, les radiateurs du bâtiment passent en **Arrêt avec garde-fou hors-gel** : Hors-gel automatique si la pièce descend sous 7 °C (hystérésis 1 °C) ou si la sonde est indisponible. L'option permet aussi de choisir **Hors-gel** directement.
- **Ordre des priorités** : **Vacances** > **Fenêtre ouverte** (Arrêt par défaut sur les nouvelles installations) > **Absence** (capteur, entités `person` ou `group`, avec délai réglable `away_delay`) > **Calendrier**.
- **Diagnostic** : l'attribut `motif_ordre` sur le thermostat central et chaque radiateur indique la cause active (`vacances`, `vacances_hors_gel`, `fenetre`, `absence`, `calendrier_inactif`, `calendrier_actif`, `manuel`, `hors_saison`…). Si un relais fil pilote ne gère pas `comfort_-1` ou `comfort_-2`, l'intégration bascule automatiquement sur `comfort` régulé à la consigne du preset et lève un avertissement (attribut `ordre_non_supporte`, Réparation HA et alerte sur la carte).

### Panneau latéral « Chauffage » (barre gauche Home Assistant)

L'intégration ajoute automatiquement une entrée **Chauffage** (`mdi:radiator`) dans le menu latéral de Home Assistant, sans configuration manuelle :

- **Vue globale** : pièces en chauffe, temps de chauffe et consommation (jour et total), alertes actives (fenêtres ouvertes, sondes KO, surchauffe, détecteur instable, ordre fil pilote non supporté).
- **Un onglet par bâtiment** : thermostat central interactif (mode, préréglage, consigne), interrupteur **Mode Vacances** et date de fin, présence et personnes, calendrier et saison.
- **Grille des radiateurs** : température, consigne, ordre fil pilote réel, `motif_ordre`, chauffe et kWh du jour, alertes, contrôles rapides.
- **Barre « Période »** en haut : **Aujourd'hui / 7 jours / 30 jours / 12 mois** (périodes glissantes, ouverture toujours sur Aujourd'hui). Elle s'applique aux KPI (« Conso 7 derniers jours »…), aux kWh et au temps de chauffe des tuiles radiateurs, et à la répartition.
- **Répartition & Historique** : son propre sélecteur suit la barre du haut, mais on peut le changer seul pour cette section. La vue **Par année** donne le total de chaque année civile disponible (2026, 2025…, la plus récente d'abord) ; un clic sur une année affiche son détail par pièce et par bâtiment. Il affiche la consommation et le temps de chauffe par pièce et par bâtiment, plus un graphique dans le temps (heures pour Aujourd'hui, jours pour 7 et 30 jours, mois pour 12 mois). Les données viennent des **statistiques longue durée** de Home Assistant (`recorder/statistics_during_period`) sur les capteurs cumulés de l'intégration (`state_class: total_increasing`). Un message s'affiche tant que les statistiques ne sont pas encore calculées (environ 1 h après l'installation). Aucune dépendance externe.
- **Températures des pièces** : une courbe par pièce (sonde de la pièce), consigne en pointillés sur Aujourd'hui (24 h), moyenne et bande min/max sur 7 jours, 30 jours ou 12 mois. Un clic sur la légende masque ou affiche une pièce, et un choix **Température / Humidité** affiche l'humidité.
- **Consommation par radiateur** : temps de chauffe et kWh de la période pour chaque pièce, 🔌 compteur réel ou ≈ estimation, ligne Σ Total.
- **Puissance des radiateurs** : mini-cartes avec la puissance instantanée en W et une courbe de la période. Le capteur de puissance est trouvé sur l'appareil du compteur lié au radiateur ; la carte est masquée s'il n'y en a pas.
- **Sondes** : pour chaque pièce, la sonde utilisée (température), l'humidité et la pile du même appareil, mise en évidence si elle est indisponible.
- **Journal d'activité** (en bas) : changements de mode, décisions fil pilote avec leur motif, fenêtres, absence, mode Vacances, sur 7 jours (logbook). Filtre par bâtiment ou par radiateur, bouton « Voir plus ».
- **Options** (sur le thermostat central) : afficher/masquer le panneau (`panel_enabled`, activé par défaut), personnaliser le titre (`panel_title`), réserver aux administrateurs (`panel_admin_only`).

<p align="center">
  <img src="https://raw.githubusercontent.com/XAV59213/chauffage/main/docs/images/panneau-chauffage.png" alt="Panneau latéral Chauffage Home Assistant" width="760">
</p>
