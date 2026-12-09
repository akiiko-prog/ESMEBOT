# ESMEBOT : site web d'interface (page téléphone)

Robot guide de 1,20 m pour les portes ouvertes de l'ESME. Le visiteur scanne un QR code,
choisit une salle sur son téléphone, et le robot l'y emmène (ROS 2 Jazzy + Nav2 sur un
Raspberry Pi 5). Ce dépôt, branche `autonome`, contient la navigation et le site.

Ruben débute : explique simplement, en français, et montre le résultat dans l'aperçu.

## Fichiers du site
- `robot_nav/tools/interface_web.html` : LA page (HTML + CSS + JS dans un seul fichier).
- `robot_nav/tools/interface_web.py` : serveur sur le Pi (Python stdlib + rclpy). Ne pas le
  modifier sans raison : il pilote le vrai robot.
- `robot_nav/tools/apercu/faux_robot.py` : faux serveur pour le PC, mêmes adresses, robot
  simulé. Si on ajoute une adresse d'API dans le .py, l'ajouter aussi ici.
- Aperçu : `python robot_nav/tools/apercu/faux_robot.py` puis http://localhost:8080/?k=test
  (voir `robot_nav/tools/apercu/LISEZMOI.md`).

## API (identique sur le Pi et le faux robot)
Toutes les adresses prennent `?k=<clé>` sauf STOP.
- `GET /api/etat` → `{base, actif, source: 'nav'|'clavier'|null, bras, nav: {dest, statut:
  'repos'|'en route'|'arrive'|'echec'|'refuse'|'stop'|'annule', reste}, lieux: [noms], loc:
  {statut: 'en cours'|'ok'|'douteuse'|'echec', score} | null}`. La page l'interroge toutes les 0,7 s.
- `POST /api/stop` (sans clé), `/api/on`, `/api/aller?lieu=NOM`, `/api/bras?on=0|1`,
  `/api/relocaliser`. Erreur → code 409 et `{erreur: "texte"}`.

## Règles à garder
- Sécurité d'abord : le bouton STOP reste rouge, énorme, en haut, toujours visible, déclenché
  au `pointerdown` et sans clé. Les destinations restent grisées tant que le robot n'est pas
  prêt (ON, localisation ok, pas en mode clavier).
- Un seul fichier HTML autonome : pas de framework, pas de CDN, pas d'Internet (le téléphone
  est sur le Wi-Fi de l'école, le Pi n'a pas forcément Internet). Une image ou une police
  peut être un fichier à côté de la page : le faux robot sert tout le dossier, mais
  interface_web.py n'envoie que les fichiers listés dans `FICHIERS` (aujourd'hui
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

**Fait pendant cette séance :**
- Aperçu à côté du code : le faux robot recharge la page tout seul à chaque `Ctrl+S`.
- Page aux couleurs ESME (fond bleu clair, bandeau bleu + liseré vert, destinations bleues,
  bras en rose), police Kumbh Sans et logo ESME posés à côté de la page ; STOP inchangé.
- `interface_web.py` envoie aussi la police et le logo (liste `FICHIERS`), testé sur PC
  avec un faux ROS.
- Lieux renommés (Accueil, FabLab, Parcours, Admissions) dans `maps/hall_lieux.yaml`,
  ordre des boutons fixé par `ORDRE` (6 cases, 2 encore libres), bouton des bras plus clair.

**Prochaine étape :**
- Tester sur le vrai Pi : copier `hall_lieux.yaml` (nouveaux noms), vérifier que la police
  et le logo s'affichent sur un téléphone, puis enregistrer les 2 destinations manquantes.
