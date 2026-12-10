# Concevoir le site du robot dans VS Code

La page téléphone du robot est `robot_nav/tools/site_telephone/page.html`. Sur le robot, c'est
`serveur.py` (Raspberry Pi + ROS 2) qui l'envoie. Sur un PC, `faux_robot.py` envoie
la même page avec un robot simulé : on peut tout tester sans le Pi.

## Lancer l'aperçu
1. Ouvrir le dossier du dépôt dans VS Code.
2. `Ctrl+Maj+B` (tâche « Aperçu du site (faux robot) »), ou dans un terminal :
   `cd robot_nav/tools/site_telephone/apercu_pc` puis `python faux_robot.py`
3. `Ctrl+Maj+P` → « Simple Browser: Show » → `http://localhost:8080/?k=test`
   (ou dans Chrome, avec F12 → mode téléphone pour voir la taille d'un écran de mobile).
4. Pour l'avoir à côté du code : faire glisser l'onglet de l'aperçu vers le bord droit de
   l'éditeur. L'aperçu se recharge tout seul à chaque `Ctrl+S` du HTML (ou d'une image à
   côté). Ce rechargement automatique n'existe que dans l'aperçu, pas sur le vrai robot.

Scénarios : ajouter à l'adresse `&panne=base`, `&panne=perdu`, `&panne=douteuse`,
`&panne=clavier` ou `&panne=vide`.

## Avec Claude Code
Ouvrir le panneau Claude Code (icône ✱ en haut à droite de l'éditeur) et lui demander, par
exemple : « Mets la page aux couleurs ESME en gardant le bouton STOP rouge ». Il lit le
`CLAUDE.md` du dépôt, qui lui explique les règles de la page.
