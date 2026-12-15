# ESMEBOT : site web d'interface (page téléphone)

Robot guide de 1,20 m pour les portes ouvertes de l'ESME. Le visiteur scanne un QR code,
choisit une salle sur son téléphone, et le robot l'y emmène (ROS 2 Jazzy + Nav2 sur un
Raspberry Pi 5). Ce dépôt, branche `autonome`, contient la navigation et le site.

Ruben débute : explique simplement, en français, et montre le résultat dans l'aperçu.

## Fichiers du site
Tout est dans `robot_nav/tools/site_telephone/` (plan complet du dépôt : README.md).
- `page.html` : LA page (HTML + CSS + JS dans un seul fichier).
- `serveur.py` : serveur sur le Pi (Python stdlib + rclpy). Ne pas le
  modifier sans raison : il pilote le vrai robot.
- `apercu_pc/faux_robot.py` : faux serveur pour le PC, mêmes adresses, robot
  simulé. Si on ajoute une adresse d'API dans le .py, l'ajouter aussi ici.
- Aperçu : `Ctrl+Maj+B`, ou `python robot_nav/tools/site_telephone/apercu_pc/faux_robot.py`,
  puis http://localhost:8080/?k=test (voir `apercu_pc/LISEZMOI.md`).
- Sur le Pi, `serveur.py` importe `../navigation/lieux.py` et lance `../localiser.py`
  (branche `reperer`, posé directement dans `tools/` quand les branches sont réunies).

## API (identique sur le Pi et le faux robot)
Toutes les adresses prennent `?k=<clé>` sauf STOP.
- `GET /api/etat` → `{base, actif, source: 'nav'|'clavier'|null, bras, nav: {dest, statut:
  'repos'|'en route'|'arrive'|'echec'|'refuse'|'stop'|'annule', reste}, lieux: [noms], loc:
  {statut: 'en cours'|'ok'|'douteuse'|'echec', score} | null}`. La page l'interroge toutes les 0,7 s.
- `POST /api/stop` (sans clé), `/api/on`, `/api/aller?lieu=NOM`, `/api/bras?on=0|1`,
  `/api/relocaliser`. Erreur → code 409 et `{erreur: "texte"}`.

## Règles à garder
- Sécurité d'abord : le bouton STOP reste rouge, en haut, toujours visible. Il est énorme
  (classe `.bouge`) dès que le robot roule, est au clavier, bouge les bras, ou que la
  connexion est perdue ; il ne rétrécit (60 px de haut minimum ; ON, en dessous, grandit
  alors) que si le robot est sûrement à l'arrêt. Il est déclenché au `pointerdown` et sans
  clé. Les destinations restent grisées tant que le robot n'est pas prêt (ON, localisation
  ok, pas en mode clavier).
- Un seul fichier HTML autonome : pas de framework, pas de CDN, pas d'Internet (le téléphone
  est sur le Wi-Fi de l'école, le Pi n'a pas forcément Internet). Une image ou une police
  peut être un fichier à côté de la page : le faux robot sert tout le dossier, mais
  serveur.py n'envoie que les fichiers listés dans `FICHIERS` (aujourd'hui
  KumbhSans.woff2 et logo_esme.png) : y ajouter tout nouveau fichier. Sinon, data: URL.
- Mobile d'abord (écran ~390 px), gros boutons, lisible par des familles.
- Ne jamais écrire la vraie clé du QR code, l'IP ou l'adresse MAC du Pi dans le dépôt
  (dépôt public). La clé de test du faux robot est `test`.

## Identité visuelle ESME
Couleurs du site esme.fr : bleu #17418F, marine #0A1B3C, vert #2ED9A3, bleu clair #DFF3FD,
rose #EB63A0. Police Kumbh Sans (repli : system-ui, Arial). Le robot est peint bleu en haut,
vert en bas, logo ESME blanc.

## Git
Branches par lot : `autonome` (ce site), `reperer`, `Deplacer`, `presenter`. Ruben pousse
lui-même ; ne pas pousser sur `main` sans son accord.

## Où on en est
_Dernière mise à jour : 15 décembre 2026_

**Fait pendant cette séance :**
- Aperçu vérifié après le rangement de `tools/` : page, police, logo et les 6 adresses de
  l'API répondent. Python installé sur le PC (Microsoft Store), `Ctrl+Maj+B` peut marcher.
- Destinations 5 et 6 nommées dans `ORDRE` (page.html) : `Professeurs` et
  `Projets Etudiants`. Grises tant qu'elles ne sont pas enregistrées sur le Pi.
- Les 6 boutons de destination ont la même mise en forme : le style à part des cases
  vides (`.lieu.libre` : pointillés, texte plus petit) est supprimé.
- Procédure écrite pour remplacer l'ancien site sur le Pi (scp des dossiers
  `site_telephone/`, `navigation/`, `demarrage/`, sauvegardes `.avant`, nouveau
  `robot.service`).

**Prochaine étape :**
- Sur le Pi : installer le nouveau site et le nouveau `robot.service` (arrêter le robot,
  sauvegarder, copier, `daemon-reload`, `restart`), vérifier sur un téléphone, puis
  supprimer les vieux fichiers de `tools/` (garder `localiser.py`).
- Enregistrer les 2 nouveaux lieux devant les salles :
  `python3 lieux.py ajouter Professeurs` et `python3 lieux.py ajouter "Projets Etudiants"`
  (nom écrit exactement comme dans `ORDRE`).

**Ambitions suivantes (plus tard) :**
- Aujourd'hui, seul le hall est cartographié (lieux dans `maps/hall_lieux.yaml`).
- Pi autonome sur batterie : plus de câble branché sur le secteur.
- Capteurs à ultrasons pour voir les petits obstacles que le lidar rate (pieds de tables,
  chaises…). Côté Nav2 c'est branché (commit b7cfd3c) ; reste à mesurer les positions
  des capteurs sur le robot et à recevoir les mesures de base_node (branche Deplacer).
- Cartographier tout le 2ᵉ étage, pas seulement le hall, pour que le robot aille plus loin
  (nouvelle carte, nouveaux lieux, donc plus de boutons sur la page). Chaque bouton de
  destination (`ORDRE` dans page.html) aura alors son propre point sur la carte. Les lieux
  sont rangés par carte (`~/maps/<carte>_lieux.yaml`) : sur une nouvelle carte, il faudra
  ré-enregistrer TOUS les lieux, y compris ceux du hall, car les coordonnées changent.
