"""Interface web du robot guide (telephone ou PC, sur le Wi-Fi IONIS).
    python3 serveur.py [--port 8080] [--carte hall]
Affiche au demarrage l'adresse a ouvrir (avec la cle). Boutons : STOP, ON, un bouton par
lieu enregistre avec navigation/lieux.py.
Le mode MANUEL reste au clavier (teleop) et a la priorite.

Securite : toute commande demande la cle secrete (~/.robot_web_cle), contenue dans le lien
du QR code. STOP ici est un arret LOGICIEL par Wi-Fi : il ne remplace pas un vrai bouton
d'arret d'urgence qui coupe les moteurs.
"""
import json
import math
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import rclpy
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import Bool, String

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, '..', 'navigation'))
import lieux  # noqa: E402  (dossier navigation/ : charger(), fichier())

CLE_FICHIER = os.path.expanduser('~/.robot_web_cle')
PAGE = os.path.join(ICI, 'page.html')
# Fichiers poses a cote de la page (police, logo) : seuls ceux-ci sont envoyes, sans cle
# (rien de secret dedans). Pour en ajouter un, l'ajouter ici ET dans apercu_pc/faux_robot.py.
FICHIERS = {'/KumbhSans.woff2': 'font/woff2', '/logo_esme.png': 'image/png'}


def cle_secrete():
    try:
        with open(CLE_FICHIER) as f:
            k = f.read().strip()
            if k:
                return k
    except OSError:
        pass
    k = secrets.token_urlsafe(6)
    with open(CLE_FICHIER, 'w') as f:
        f.write(k + '\n')
    os.chmod(CLE_FICHIER, 0o600)
    return k


def ip_locale():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))  # aucun paquet envoye : sert juste a choisir l'interface
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


class Robot(Node):
    def __init__(self, carte):
        super().__init__('interface_web')
        self.carte = carte
        self.cg = ReentrantCallbackGroup()
        self.pub_actif = self.create_publisher(Bool, 'robot_actif', 10)
        self.pub_bras = self.create_publisher(Bool, 'arms_swing', 10)
        self.create_subscription(String, 'robot_base/etat', self.on_etat, 10, callback_group=self.cg)
        self.ac = ActionClient(self, NavigateToPose, 'navigate_to_pose', callback_group=self.cg)
        self.lock = threading.Lock()
        self.base = {}
        self.t_base = 0.0
        self.seq = 0
        self.goal_h = None
        self.nav = {'dest': None, 'statut': 'repos', 'reste': None}
        self.reloc_en_cours = False

    # ---------- etat ----------
    def on_etat(self, msg):
        try:
            d = json.loads(msg.data)
        except ValueError:
            return
        with self.lock:
            self.base, self.t_base = d, time.monotonic()

    def etat(self):
        with self.lock:
            base_ok = time.monotonic() - self.t_base < 2.0
            return {
                'base': base_ok,
                'actif': bool(self.base.get('actif')) if base_ok else False,
                'source': self.base.get('source') if base_ok else None,
                'bras': bool(self.base.get('bras')) if base_ok else False,
                'nav': dict(self.nav),
                'lieux': sorted(lieux.charger(self.carte), key=cle_tri),
                'loc': etat_localisation(),
            }

    # ---------- commandes ----------
    def annuler_trajet(self):
        with self.lock:
            self.seq += 1
            h, self.goal_h = self.goal_h, None
            if self.nav['statut'] == 'en route':
                self.nav['statut'] = 'stop'
        if h is not None:
            h.cancel_goal_async()

    def stop(self):
        for _ in range(3):  # 3 fois : le Wi-Fi/DDS peut perdre un message
            self.pub_actif.publish(Bool(data=False))
        self.annuler_trajet()
        self.get_logger().warn('STOP demande depuis l\'interface web')

    def relocaliser(self):
        """Annule le trajet et relance localiser.py (robot immobile, ~10-20 s)."""
        with self.lock:
            if self.reloc_en_cours:
                return 'Localisation deja en cours'
            self.reloc_en_cours = True
        self.annuler_trajet()
        with open(LOC_LOG, 'w') as f:
            f.write('Localisation...\n')
        threading.Thread(target=self._relocaliser, daemon=True).start()
        self.get_logger().info('Relocalisation demandee depuis l\'interface web')
        return None

    def _relocaliser(self):
        try:
            time.sleep(1.5)  # laisser le robot s'arreter completement
            r = subprocess.run(['timeout', '90', sys.executable, '-u', LOCALISER],
                               capture_output=True, text=True)
            txt = r.stdout + r.stderr
            if 'Position envoyee' not in txt:
                txt += '\nECHEC de la localisation\n'
            with open(LOC_LOG, 'w') as f:
                f.write(txt)
            self.get_logger().info('Relocalisation : ' + txt.strip().splitlines()[0][:120])
        finally:
            with self.lock:
                self.reloc_en_cours = False

    def bras(self, on):
        """Balancement des bras (servos sur l'ESP32), independant du ON/STOP des roues."""
        self.pub_bras.publish(Bool(data=on))
        self.get_logger().info('Bras ' + ('ON' if on else 'OFF') + ' depuis l\'interface web')

    def on(self):
        for _ in range(3):
            self.pub_actif.publish(Bool(data=True))
        self.get_logger().info('ON demande depuis l\'interface web')

    def aller(self, nom):
        e = self.etat()
        if not e['base']:
            return 'Le robot ne repond pas (base_node arrete ?)'
        # Sans position fiable, Nav2 planifie depuis un faux point de depart (07/12 :
        # le robot est parti vers un pilier). Pas de fichier = interface lancee a la main.
        loc = e['loc']
        if loc is not None and loc['statut'] == 'en cours':
            return 'Attends la fin de la localisation'
        if loc is not None and loc['statut'] != 'ok':
            return 'Position douteuse : appuie sur Relocaliser'
        if not e['actif']:
            return 'Robot bloque : appuie d\'abord sur ON'
        if e['source'] == 'clavier':
            return 'Le clavier est en mode MANUEL : passe-le en AUTO (touche a)'
        p = lieux.charger(self.carte).get(nom)
        if p is None:
            return f'Lieu inconnu : {nom}'
        if not self.ac.server_is_ready():
            return 'Nav2 ne repond pas'
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = 'map'
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x, goal.pose.pose.position.y = float(p['x']), float(p['y'])
        th = math.radians(float(p['cap']))
        goal.pose.pose.orientation.z, goal.pose.pose.orientation.w = math.sin(th / 2), math.cos(th / 2)
        with self.lock:
            self.seq += 1
            seq = self.seq
            old, self.goal_h = self.goal_h, None
            self.nav = {'dest': nom, 'statut': 'en route', 'reste': None}
        if old is not None:
            old.cancel_goal_async()
        fut = self.ac.send_goal_async(goal, feedback_callback=lambda m: self.on_fb(seq, m))
        fut.add_done_callback(lambda f: self.on_accepte(seq, f))
        self.get_logger().info(f'Destination : {nom}')
        return None

    def on_fb(self, seq, m):
        with self.lock:
            if seq == self.seq and self.nav['statut'] == 'en route':
                self.nav['reste'] = round(m.feedback.distance_remaining, 1)

    def on_accepte(self, seq, f):
        h = f.result()
        with self.lock:
            courant = seq == self.seq
            if courant and (h is None or not h.accepted):
                self.nav['statut'] = 'refuse'
                return
            if courant:
                self.goal_h = h
        if not courant:
            if h is not None and h.accepted:
                h.cancel_goal_async()  # STOP ou autre lieu entre-temps
            return
        h.get_result_async().add_done_callback(lambda r: self.on_resultat(seq, r))

    def on_resultat(self, seq, f):
        r = f.result()
        status = r.status if r is not None else None
        with self.lock:
            if seq != self.seq:
                return
            self.goal_h = None
            self.nav['statut'] = {4: 'arrive', 5: 'annule', 6: 'echec'}.get(status, 'echec')
            if status == 4:
                self.nav['reste'] = 0.0
        self.get_logger().info(f"{self.nav['dest']} : {self.nav['statut']}")


LOC_LOG = '/tmp/localisation.log'  # ecrit par demarrer_robot.sh et par le bouton Relocaliser
# localiser.py vient de la branche reperer : sur le Pi il est directement dans tools/
LOCALISER = os.path.join(ICI, '..', 'localiser.py')


def etat_localisation():
    """{'statut': 'en cours'|'ok'|'douteuse'|'echec', 'score': float|None}, None si jamais lancee."""
    try:
        txt = open(LOC_LOG).read()
    except OSError:
        return None
    if 'ECHEC' in txt:
        return {'statut': 'echec', 'score': None}
    score = None
    for mot in txt.split('score ')[1:]:
        try:
            score = float(mot.split(',')[0])
        except ValueError:
            pass
    if 'Position envoyee' not in txt or score is None:
        return {'statut': 'en cours', 'score': None}
    return {'statut': 'ok' if score >= 0.5 else 'douteuse', 'score': round(score, 2)}


def cle_tri(nom):
    """Tri naturel : 2.2 avant 2.10, les noms avant ou apres selon les chiffres."""
    out = []
    for part in nom.replace('_', '.').split('.'):
        out.append((0, int(part), '') if part.isdigit() else (1, 0, part.lower()))
    return out


def handler_pour(robot, cle):
    page = open(PAGE, 'rb').read()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def envoyer(self, code, corps, type_='application/json'):
            if isinstance(corps, (dict, list)):
                corps = json.dumps(corps).encode()
            elif isinstance(corps, str):
                corps = corps.encode()
            self.send_response(code)
            self.send_header('Content-Type', type_ + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def cle_ok(self, q):
            return secrets.compare_digest(q.get('k', [''])[0], cle)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == '/':
                if not self.cle_ok(q):
                    return self.envoyer(403, '<h1>Lien invalide : scanne le QR code du robot.</h1>',
                                        'text/html')
                return self.envoyer(200, page, 'text/html')
            if u.path == '/api/etat':
                if not self.cle_ok(q):
                    return self.envoyer(403, {'erreur': 'cle'})
                return self.envoyer(200, robot.etat())
            if u.path in FICHIERS:
                chemin = os.path.join(os.path.dirname(PAGE), u.path.lstrip('/'))
                if os.path.isfile(chemin):
                    with open(chemin, 'rb') as f:
                        corps = f.read()
                    self.send_response(200)
                    self.send_header('Content-Type', FICHIERS[u.path])
                    self.send_header('Cache-Control', 'max-age=86400')
                    self.send_header('Content-Length', str(len(corps)))
                    self.end_headers()
                    return self.wfile.write(corps)
            self.envoyer(404, {'erreur': 'introuvable'})

        def do_POST(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            # STOP marche meme sans la cle : n'importe qui doit pouvoir arreter le robot
            if u.path == '/api/stop':
                robot.stop()
                return self.envoyer(200, {'ok': True})
            if not self.cle_ok(q):
                return self.envoyer(403, {'erreur': 'cle'})
            if u.path == '/api/on':
                robot.on()
                return self.envoyer(200, {'ok': True})
            if u.path == '/api/aller':
                err = robot.aller(q.get('lieu', [''])[0])
                return self.envoyer(200 if err is None else 409, {'ok': err is None, 'erreur': err})
            if u.path == '/api/bras':
                robot.bras(q.get('on', ['0'])[0] == '1')
                return self.envoyer(200, {'ok': True})
            if u.path == '/api/relocaliser':
                err = robot.relocaliser()
                return self.envoyer(200 if err is None else 409, {'ok': err is None, 'erreur': err})
            self.envoyer(404, {'erreur': 'introuvable'})
    return H


def main():
    a = sys.argv[1:]
    port, carte = 8080, 'hall'
    if '--port' in a:
        port = int(a[a.index('--port') + 1])
    if '--carte' in a:
        carte = a[a.index('--carte') + 1]
    rclpy.init()
    robot = Robot(carte)
    ex = MultiThreadedExecutor(num_threads=4)
    ex.add_node(robot)
    threading.Thread(target=ex.spin, daemon=True).start()
    cle = cle_secrete()
    srv = ThreadingHTTPServer(('0.0.0.0', port), handler_pour(robot, cle))
    url = f'http://{ip_locale()}:{port}/?k={cle}'
    with open('/tmp/interface_web_url.txt', 'w') as f:
        f.write(url + '\n')
    print(f'Interface web : {url}', flush=True)
    print(f'Lieux : {lieux.fichier(carte)}', flush=True)
    # rclpy intercepte SIGTERM/SIGINT sans arreter le serveur web (le port restait pris,
    # 07/12) : on arrete le serveur nous-memes.
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=srv.shutdown).start())
    signal.signal(signal.SIGINT, lambda *_: threading.Thread(target=srv.shutdown).start())
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        ex.shutdown()
        robot.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
