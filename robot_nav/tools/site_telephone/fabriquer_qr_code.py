"""Fabrique l'image du QR code de l'interface web, a imprimer et coller sur le robot.
    python3 fabriquer_qr_code.py [sortie.png] [--ip <IP du Pi>] [--port 8080]
Le lien contient la cle secrete (~/.robot_web_cle) : ne pas diffuser l'image hors de l'equipe.
A refaire seulement si l'adresse IP du Pi change (ou si on change la cle).
Necessite : sudo apt install python3-qrcode
"""
import os
import sys

import qrcode
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from serveur import cle_secrete, ip_locale  # noqa: E402


def police(taille):
    for f in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
              '/usr/share/fonts/truetype/freefont/FreeSansBold.ttf'):
        if os.path.exists(f):
            return ImageFont.truetype(f, taille)
    return ImageFont.load_default()


def main():
    a = sys.argv[1:]
    ip, port = None, 8080
    if '--ip' in a:
        i = a.index('--ip')
        ip = a[i + 1]
        del a[i:i + 2]
    if '--port' in a:
        i = a.index('--port')
        port = int(a[i + 1])
        del a[i:i + 2]
    out = a[0] if a else '/tmp/qr_robot.png'
    ip = ip or ip_locale()
    url = f'http://{ip}:{port}/?k={cle_secrete()}'

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=20, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img_qr = qr.make_image(fill_color='black', back_color='white').convert('RGB')

    w = img_qr.width
    haut, bas = 130, 120
    img = Image.new('RGB', (w, img_qr.height + haut + bas), 'white')
    img.paste(img_qr, (0, haut))
    d = ImageDraw.Draw(img)

    def centre(texte, y, f):
        x0, _, x1, _ = d.textbbox((0, 0), texte, font=f)
        d.text(((w - (x1 - x0)) / 2, y), texte, fill='black', font=f)
    centre('Robot guide', 25, police(70))
    centre('1. Wi-Fi IONIS   2. Scanne le code', img_qr.height + haut + 10, police(34))
    centre(f'{ip}:{port}', img_qr.height + haut + 60, police(30))
    img.save(out)
    print(f'QR code : {out}\nLien : {url}')


if __name__ == '__main__':
    main()
