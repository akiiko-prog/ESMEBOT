#!/usr/bin/env python3
"""Verifie l'alimentation du Raspberry Pi 5 (tension 5 V et sous-tensions).

Au demarrage : mesure pendant 30 s et ecrit un verdict (OK / LIMITE / ALERTE).
Ensuite : continue a surveiller et ecrit une ligne a chaque sous-tension
ou chute de tension (utile pour voir ce qui se passe au demarrage des moteurs).

    python3 verifier_alimentation.py            # verdict puis surveillance (Ctrl+C pour quitter)
    python3 verifier_alimentation.py --une-fois # une seule mesure, puis quitte

Journal : /tmp/alimentation.log (et l'ecran).
La tension exacte demande que l'utilisateur soit dans le groupe "video"
(sudo usermod -aG video ruben). Sans lui, seules les alarmes sont lues.
Pas besoin de ROS.
"""
import glob
import re
import signal
import subprocess
import sys
import time

JOURNAL = '/tmp/alimentation.log'
DUREE_DEMARRAGE = 30.0   # s de mesure pour le verdict de demarrage
PERIODE = 1.0            # s entre deux mesures

# Seuils sur la tension d'entree 5 V (EXT5V). Le Pi 5 signale une
# sous-tension vers 4,63 V ; avant le cable court, on mesurait 4,5 V.
SEUIL_OK = 4.90
SEUIL_LIMITE = 4.75

# Bits de get_throttled (documentation Raspberry Pi)
BITS = {
    0: 'sous-tension EN CE MOMENT',
    1: 'frequence CPU limitee',
    2: 'Pi ralenti (throttled)',
    3: 'limite de temperature',
    16: 'sous-tension depuis le demarrage',
    17: 'frequence limitee depuis le demarrage',
    18: 'ralenti depuis le demarrage',
    19: 'limite de temperature depuis le demarrage',
}

continuer = True


def arreter(*_):
    global continuer
    continuer = False


def ecrire(texte):
    ligne = time.strftime('%H:%M:%S ') + texte
    print(ligne, flush=True)
    with open(JOURNAL, 'a') as f:
        f.write(ligne + '\n')


def lire_tension():
    """Tension d'entree 5 V en volts, ou None si illisible (groupe video manquant)."""
    try:
        sortie = subprocess.run(['vcgencmd', 'pmic_read_adc', 'EXT5V_V'],
                                capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'=([\d.]+)V', sortie)
    return float(m.group(1)) if m else None


def lire_throttled():
    """Valeur de get_throttled (entier), par vcgencmd (groupe video).
    Sans le groupe video : seule l'alarme de sous-tension en cours (hwmon rpi_volt).
    (On ne lit plus /sys/.../get_throttled : obsolete, le noyau ecrit un WARNING a chaque lecture.)"""
    try:
        sortie = subprocess.run(['vcgencmd', 'get_throttled'],
                                capture_output=True, text=True, timeout=3).stdout
        m = re.search(r'throttled=(0x[0-9a-fA-F]+)', sortie)
        if m:
            return int(m.group(1), 16)
    except (OSError, subprocess.TimeoutExpired):
        pass
    for alarme in glob.glob('/sys/class/hwmon/hwmon*/in0_lcrit_alarm'):
        try:
            with open(alarme) as f:
                return 1 if f.read().strip() == '1' else 0  # bit 0 = sous-tension en cours
        except OSError:
            pass
    return None


def lire_temperature():
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            return int(f.read()) / 1000.0
    except (OSError, ValueError):
        return None


def decrire(throttled):
    if throttled is None:
        return 'alarmes illisibles'
    if throttled == 0:
        return 'aucune alarme'
    return ', '.join(t for b, t in BITS.items() if throttled & (1 << b))


def verdict(tension_min, throttled):
    """OK / LIMITE / ALERTE a partir de la tension la plus basse et des alarmes."""
    if throttled is not None and throttled & ((1 << 0) | (1 << 16)):
        return 'ALERTE'
    if tension_min is None:
        return 'OK (alarmes seulement, tension inconnue)' if throttled == 0 else 'INCONNU'
    if tension_min >= SEUIL_OK:
        return 'OK'
    if tension_min >= SEUIL_LIMITE:
        return 'LIMITE'
    return 'ALERTE'


def texte_tension(v):
    return f'{v:.2f} V' if v is not None else '? V (ajouter ruben au groupe video)'


def main():
    signal.signal(signal.SIGTERM, arreter)
    signal.signal(signal.SIGINT, arreter)
    une_fois = '--une-fois' in sys.argv

    if une_fois:
        v, t = lire_tension(), lire_throttled()
        ecrire(f'Tension {texte_tension(v)} | {decrire(t)} | '
               f'temp {lire_temperature():.0f} C -> {verdict(v, t)}')
        return

    # 1) Verdict de demarrage
    ecrire(f'--- Verification de l\'alimentation ({DUREE_DEMARRAGE:.0f} s) ---')
    tensions = []
    debut = time.time()
    while continuer and time.time() - debut < DUREE_DEMARRAGE:
        v = lire_tension()
        if v is not None:
            tensions.append(v)
        time.sleep(PERIODE)
    t = lire_throttled()
    if tensions:
        vmin, vmoy = min(tensions), sum(tensions) / len(tensions)
        resume = f'tension min {vmin:.2f} V, moyenne {vmoy:.2f} V'
    else:
        vmin = None
        resume = 'tension ' + texte_tension(None)
    ecrire(f'Demarrage : {resume} | {decrire(t)} -> {verdict(vmin, t)}')

    # 2) Surveillance : une ligne seulement quand quelque chose change
    ecrire('Surveillance : une ligne a chaque chute de tension ou nouvelle alarme.')
    t_avant = t
    plus_basse = vmin
    while continuer:
        v, t = lire_tension(), lire_throttled()
        if t != t_avant:
            ecrire(f'Alarmes : {decrire(t)} (tension {texte_tension(v)})')
            t_avant = t
        if v is not None and v < SEUIL_OK and (plus_basse is None or v < plus_basse - 0.02):
            ecrire(f'Chute : {v:.2f} V -> {verdict(v, t)}')
            plus_basse = v
        time.sleep(PERIODE)
    ecrire('Arret de la surveillance.')


if __name__ == '__main__':
    main()
