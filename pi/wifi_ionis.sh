#!/bin/bash
# Ajoute le Wi-Fi IONIS (WPA2-Entreprise, PEAP / MSCHAPv2) au robot.
# Lancer sur le Pi :  sudo bash ~/wifi_ionis.sh
# Le mot de passe n'est jamais ecrit en clair : seul son hash NT (suffisant pour MSCHAPv2) est stocke,
# dans /etc/netplan/60-ionis.yaml lisible par root uniquement.
# Le reseau "Test" (partage de connexion) reste configure en secours.
set -eu
if [ "$(id -u)" -ne 0 ]; then echo "Lance-le avec sudo"; exit 1; fi

read -rp "Identifiant IONIS : " ID
read -rsp "Mot de passe IONIS (ne s'affiche pas) : " PW; echo

PYCODE=$(cat <<'EOF'
import struct, sys
def md4(m):
    rol = lambda x, n: ((x << n) | (x >> (32 - n))) & 0xffffffff
    ml = len(m) * 8
    m += b"\x80" + b"\x00" * ((55 - len(m)) % 64) + struct.pack("<Q", ml)
    h = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476]
    order3 = (0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15)
    for off in range(0, len(m), 64):
        X = struct.unpack("<16I", m[off:off + 64])
        a, b, c, d = h
        for r in range(3):
            for i in range(16):
                if r == 0:
                    k, f, add, s = i, (b & c) | (~b & d), 0, (3, 7, 11, 19)[i % 4]
                elif r == 1:
                    k, f, add, s = (i % 4) * 4 + i // 4, (b & c) | (b & d) | (c & d), 0x5a827999, (3, 5, 9, 13)[i % 4]
                else:
                    k, f, add, s = order3[i], b ^ c ^ d, 0x6ed9eba1, (3, 9, 11, 15)[i % 4]
                a, b, c, d = d, rol((a + f + X[k] + add) & 0xffffffff, s), b, c
        h = [(x + y) & 0xffffffff for x, y in zip(h, (a, b, c, d))]
    return struct.pack("<4I", *h).hex()
print(md4(sys.stdin.buffer.read().decode("utf-8").encode("utf-16le")))
EOF
)
HASH=$(printf '%s' "$PW" | python3 -c "$PYCODE")
unset PW
ID_ESC=${ID//\'/\'\'}

F=/etc/netplan/60-ionis.yaml
umask 077
cat > "$F" <<EOF
network:
  version: 2
  wifis:
    wlan0:
      dhcp4: true
      access-points:
        "IONIS":
          auth:
            key-management: eap-sha256
            method: peap
            identity: '$ID_ESC'
            password: "hash:$HASH"
            phase2-auth: "MSCHAPV2"
EOF
chmod 600 "$F"

netplan generate
netplan apply
echo "Connexion en cours, 25 s..."
sleep 25
networkctl status wlan0 --no-pager | grep -E "State|Address|WiFi access point" || true
