"""Faux robot pour concevoir la page web SANS le Raspberry Pi (ni ROS 2).

    python faux_robot.py            puis ouvrir  http://localhost:8080/?k=test

Il sert la vraie page ../interface_web.html et repond aux memes adresses que
interface_web.py (/api/etat, /api/stop, /api/on, /api/aller, /api/bras,
/api/relocaliser), avec un robot simule : il "roule" vers la salle choisie a
0,5 m/s, la localisation dure 4 s, etc. Rien n'est envoye a un vrai robot.

Recharger la page apres chaque modification du HTML (F5) : le fichier est relu
a chaque visite. Python seul suffit (aucune installation).

Scenarios a tester depuis la barre d'adresse (en plus de ?k=test) :
    &panne=base     robot injoignable
    &panne=perdu    localisation ratee
    &panne=douteuse position douteuse
    &panne=clavier  mode MANUEL au clavier
    &panne=vide     aucun lieu enregistre
"""
import json
import os
import random
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ICI = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(ICI, '..', 'interface_web.html')

# Rechargement automatique (apercu seulement, jamais sur le Pi) : ce petit script est
# ajoute a la page envoyee ; il demande toutes les 0,5 s si un fichier a change.
RECHARGE = b'''<script>(function(){let v=null;setInterval(async()=>{try{
const r=await fetch('/__version',{cache:'no-store'});const d=await r.json();
if(v!==null&&d.v!==v)location.reload();v=d.v;}catch(e){}},500);})();</script>
'''


def version_fichiers():
    """Date de derniere modification de la page et des fichiers a cote (logo, police...)."""
    dossier = os.path.join(ICI, '..')
    return max(os.path.getmtime(os.path.join(dossier, n)) for n in os.listdir(dossier)
               if os.path.isfile(os.path.join(dossier, n)))
CLE = 'test'
LIEUX = {'Parcours': 9.0, 'Admissions': 6.5, 'FabLab': 4.0, 'Accueil': 7.5}  # nom -> distance depuis le hall (m)
VITESSE = 0.5  # m/s


class FauxRobot:
    def __init__(self):
        self.lock = threading.Lock()
        self.actif = False
        self.bras = False
        self.nav = {'dest': None, 'statut': 'repos', 'reste': None}
        self.loc = {'statut': 'ok', 'score': 0.82}
        self.t_loc = None
        self.t_dep = None
        self.dist = None

    def _avancer(self):
        now = time.monotonic()
        if self.t_loc is not None and now - self.t_loc > 4:
            self.t_loc = None
            self.loc = {'statut': 'ok', 'score': round(random.uniform(0.6, 0.95), 2)}
        if self.nav['statut'] == 'en route':
            reste = max(0.0, self.dist - VITESSE * (now - self.t_dep))
            self.nav['reste'] = round(reste, 1)
            if reste <= 0:
                self.nav['statut'] = 'arrive'

    def etat(self, panne):
        with self.lock:
            self._avancer()
            e = {
                'base': True, 'actif': self.actif, 'source': 'nav', 'bras': self.bras,
                'nav': dict(self.nav), 'lieux': sorted(LIEUX), 'loc': dict(self.loc),
            }
        if panne == 'base':
            e.update(base=False, actif=False, source=None, bras=False)
        elif panne == 'perdu':
            e['loc'] = {'statut': 'echec', 'score': None}
        elif panne == 'douteuse':
            e['loc'] = {'statut': 'douteuse', 'score': 0.31}
        elif panne == 'clavier':
            e['source'] = 'clavier'
        elif panne == 'vide':
            e['lieux'] = []
        return e

    def stop(self):
        with self.lock:
            self.actif = False
            if self.nav['statut'] == 'en route':
                self.nav['statut'] = 'stop'

    def on(self):
        with self.lock:
            self.actif = True

    def aller(self, nom):
        with self.lock:
            if self.t_loc is not None:
                return 'Attends la fin de la localisation'
            if not self.actif:
                return "Robot bloque : appuie d'abord sur ON"
            if nom not in LIEUX:
                return f'Lieu inconnu : {nom}'
            self.dist, self.t_dep = LIEUX[nom], time.monotonic()
            self.nav = {'dest': nom, 'statut': 'en route', 'reste': None}
        return None

    def relocaliser(self):
        with self.lock:
            if self.t_loc is not None:
                return 'Localisation deja en cours'
            if self.nav['statut'] == 'en route':
                self.nav['statut'] = 'stop'
            self.t_loc = time.monotonic()
            self.loc = {'statut': 'en cours', 'score': None}
        return None


robot = FauxRobot()


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        if '/api/etat' not in self.path:  # pas de spam toutes les 0,7 s
            sys.stderr.write('  ' + self.command + ' ' + self.path + '\n')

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

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == '/':
            if q.get('k', [''])[0] != CLE:
                return self.envoyer(403, '<h1>Lien invalide : ajoute ?k=test</h1>', 'text/html')
            with open(PAGE, 'rb') as f:  # relu a chaque fois
                page = f.read()
            # apercu seulement : la page se recharge seule des qu'on enregistre un fichier
            page = page.replace(b'</body>', RECHARGE + b'</body>', 1)
            return self.envoyer(200, page, 'text/html')
        if u.path == '/__version':
            return self.envoyer(200, {'v': version_fichiers()})
        if u.path == '/api/etat':
            if q.get('k', [''])[0] != CLE:
                return self.envoyer(403, {'erreur': 'cle'})
            # la page n'envoie pas "panne" : on le lit dans l'adresse de la page (Referer)
            ref = parse_qs(urlparse(self.headers.get('Referer', '')).query)
            return self.envoyer(200, robot.etat(ref.get('panne', [''])[0]))
        # fichiers a cote de la page (images, logo...) : /logo.svg -> tools/logo.svg
        chemin = os.path.normpath(os.path.join(ICI, '..', u.path.lstrip('/')))
        if chemin.startswith(os.path.normpath(os.path.join(ICI, '..'))) and os.path.isfile(chemin):
            ext = os.path.splitext(chemin)[1].lower()
            types = {'.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg',
                     '.css': 'text/css', '.js': 'text/javascript', '.woff2': 'font/woff2'}
            with open(chemin, 'rb') as f:
                return self.envoyer(200, f.read(), types.get(ext, 'application/octet-stream'))
        self.envoyer(404, {'erreur': 'introuvable'})

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == '/api/stop':
            robot.stop()
            return self.envoyer(200, {'ok': True})
        if q.get('k', [''])[0] != CLE:
            return self.envoyer(403, {'erreur': 'cle'})
        if u.path == '/api/on':
            robot.on()
            return self.envoyer(200, {'ok': True})
        if u.path == '/api/aller':
            err = robot.aller(q.get('lieu', [''])[0])
            return self.envoyer(200 if err is None else 409, {'ok': err is None, 'erreur': err})
        if u.path == '/api/bras':
            robot.bras = q.get('on', ['0'])[0] == '1'
            return self.envoyer(200, {'ok': True})
        if u.path == '/api/relocaliser':
            err = robot.relocaliser()
            return self.envoyer(200 if err is None else 409, {'ok': err is None, 'erreur': err})
        self.envoyer(404, {'erreur': 'introuvable'})


def main():
    port = int(sys.argv[sys.argv.index('--port') + 1]) if '--port' in sys.argv else 8080
    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    print(f'Faux robot pret : http://localhost:{port}/?k={CLE}   (Ctrl+C pour arreter)', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
