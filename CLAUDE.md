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
_Dernière mise à jour : 10 décembre 2026_

**Déjà fait (commit 738d030) :** couleurs ESME, police Kumbh Sans et logo (liste
`FICHIERS`), lieux renommés (Accueil, FabLab, Parcours, Admissions) dans
`maps/hall_lieux.yaml`, ordre des boutons par `ORDRE` (6 cases, 2 libres), aperçu qui se
recharge à chaque `Ctrl+S`.

**Fait pendant cette séance (commit fd2425c) :**
- STOP et ON dans un bloc `#commandes` : STOP grand (134 px, rouge vif + halo) quand le
  robot bouge ou que la connexion est perdue, petit (60 px) à l'arrêt, ON grandit alors.
  Hauteur totale constante (la page ne saute pas), animation « bloop » de 0,5 s.
  La page démarre en `.bouge` (grand STOP) tant qu'on n'a pas de nouvelles du robot.
- Bouton des bras : plus en rose, contour bleu ESME au repos, fond marine + texte vert
  quand les bras bougent.
- Bouton Relocaliser à 3 états : discret (contour orange), `.urgent` (orange vif, plus
  grand) si la position est douteuse ou en échec, `.encours` (orange qui « respire »).
- Règle de sécurité du STOP réécrite dans ce fichier ; ambitions ajoutées plus bas.
- Dépôt rangé par rôle : `tools/site_telephone/`, `tools/navigation/`, `tools/demarrage/`,
  fichiers renommés (interface_web → page.html / serveur.py, but.py → aller_a_un_point.py,
  qr_code.py → fabriquer_qr_code.py, gen_nav2_params.py → generer_reglages_nav2.py,
  demarrage.sh → demarrer_robot.sh). Plan dans README.md.

**Prochaine étape :**
- Mettre à jour le Pi après le rangement : `git pull`, puis recopier
  `tools/demarrage/robot.service` dans `~/.config/systemd/user/`, `systemctl --user
  daemon-reload`, `systemctl --user restart robot`. Sinon le démarrage auto cherche
  l'ancien `tools/demarrage.sh` ; supprimer les vieux fichiers restés dans `tools/`.
- Vérifier les nouveaux boutons dans l'aperçu (STOP grand/petit, bras, Relocaliser).
- Tester sur le vrai Pi : copier `hall_lieux.yaml` (nouveaux noms), vérifier que la police
  et le logo s'affichent sur un téléphone, puis enregistrer les 2 destinations manquantes.

**Ambitions suivantes (plus tard) :**
- Aujourd'hui, seul le hall est cartographié (lieux dans `maps/hall_lieux.yaml`).
- Pi autonome sur batterie : plus de câble branché sur le secteur.
- Capteurs à ultrasons pour voir les petits obstacles que le lidar rate (pieds de tables,
  chaises…).
- Cartographier tout le 2ᵉ étage, pas seulement le hall, pour que le robot aille plus loin
  (nouvelle carte, nouveaux lieux, donc plus de boutons sur la page).
