#!/usr/bin/env bash
# Installe ou met à jour Jarvis sur le VPS (en root : ccs root -- bash deploiement/installer.sh).
set -euo pipefail
RACINE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOTE=jarvis.mawena.cloud
UTILISATEUR=charles-gamligo
CONF="/etc/nginx/sites-available/$HOTE.conf"

dpkg -s python3-recurring-ical-events >/dev/null 2>&1 || apt-get install -y -qq --no-install-recommends python3-recurring-ical-events

# Code (copie séparée du dépôt : un travail en cours ne touche pas la production).
rm -rf /opt/jarvis.neuf
install -d /opt/jarvis.neuf
cp -r "$RACINE/jarvis" "$RACINE/web" /opt/jarvis.neuf/
find /opt/jarvis.neuf -name __pycache__ -prune -exec rm -rf {} +
chmod -R a+rX,go-w /opt/jarvis.neuf
rm -rf /opt/jarvis
mv /opt/jarvis.neuf /opt/jarvis

install -d -m 700 -o "$UTILISATEUR" -g "$UTILISATEUR" "/home/$UTILISATEUR/.local/share/jarvis"
install -m 644 "$RACINE/deploiement/jarvis.service" /etc/systemd/system/jarvis.service
systemctl daemon-reload
systemctl enable -q jarvis
systemctl restart jarvis

# Portier d'abord : le site ne doit jamais être ouvert sans être déclaré.
if ! grep -q "\"$HOTE\"" /etc/portier/portier.toml; then
  cp -p /etc/portier/portier.toml /etc/portier/portier.toml.avant-jarvis
  cat >> /etc/portier/portier.toml <<BLOC

[[services]]
nom = "Jarvis"
hote = "$HOTE"
description = "Assistant vocal"
acces = ["$UTILISATEUR"]
BLOC
  systemctl restart portier
  sleep 2
  if ! systemctl is-active -q portier; then
    cp -p /etc/portier/portier.toml.avant-jarvis /etc/portier/portier.toml
    systemctl restart portier
    echo "Portier a refusé la configuration : remise en état." >&2
    exit 1
  fi
fi

if [ ! -d "/etc/letsencrypt/live/$HOTE" ]; then
  printf 'server { listen 80; listen [::]:80; server_name %s;\n  location /.well-known/acme-challenge/ { root /var/www/html; }\n  location / { return 404; } }\n' "$HOTE" > "$CONF"
  ln -sf "../sites-available/$HOTE.conf" "/etc/nginx/sites-enabled/$HOTE.conf"
  nginx -t && systemctl reload nginx
  certbot certonly --webroot -w /var/www/html -d "$HOTE" --non-interactive --agree-tos --register-unsafely-without-email
fi
install -m 644 "$RACINE/deploiement/$HOTE.conf" "$CONF"
ln -sf "../sites-available/$HOTE.conf" "/etc/nginx/sites-enabled/$HOTE.conf"
nginx -t && systemctl reload nginx
systemctl is-active jarvis
echo "Jarvis en ligne : https://$HOTE"
