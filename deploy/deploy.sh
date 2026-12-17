#!/bin/sh
# Copy JingweiPro to a Raspberry Pi (or any Debian machine with nginx) and (re)start it.
#   ./deploy/deploy.sh user@host            e.g. pi@raspberrypi.local
# Extra ssh options go in ZITIE_SSH_OPTS. Needs data/zitie.sqlite (tools/build_data.py).
# What the household saved lives in /var/lib/zitie on the Pi and is never touched here.
set -eu
HOST="${1:?usage: deploy/deploy.sh user@host}"
OPTS="${ZITIE_SSH_OPTS:-}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
[ -f "$HERE/data/zitie.sqlite" ] || { echo "data/zitie.sqlite is missing - run tools/build_data.py" >&2; exit 1; }

# shellcheck disable=SC2086
ssh $OPTS "$HOST" 'sudo install -d -o "$(id -un)" -g "$(id -gn)" /opt/zitie'
# shellcheck disable=SC2086
rsync -az --delete --partial -e "ssh $OPTS" \
  --exclude='__pycache__/' --exclude='.DS_Store' \
  --include='/serve.py' --include='/README.md' \
  --include='/zitie/***' --include='/web/***' --include='/deploy/***' \
  --include='/data/' --include='/data/zitie.sqlite' \
  --exclude='*' "$HERE/" "$HOST:/opt/zitie/"
# shellcheck disable=SC2086
ssh $OPTS "$HOST" 'set -eu
  if ! python3 -c "import pypinyin" 2>/dev/null; then
    sudo apt-get install -y python3-pypinyin || { sudo apt-get update && sudo apt-get install -y python3-pypinyin; }
  fi
  python3 -c "import reportlab, pypinyin"
  chmod -R a+rX /opt/zitie
  sudo install -m 644 /opt/zitie/deploy/zitie.service /etc/systemd/system/zitie.service
  sudo install -m 644 /opt/zitie/deploy/zitie.nginx /etc/nginx/sites-available/zitie
  sudo ln -sf ../sites-available/zitie /etc/nginx/sites-enabled/zitie
  sudo systemctl daemon-reload
  sudo systemctl enable zitie >/dev/null 2>&1
  sudo systemctl restart zitie
  sudo /usr/sbin/nginx -t
  sudo systemctl reload nginx
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if curl -fsS -m 3 http://127.0.0.1:8888/healthz >/dev/null 2>&1; then echo "JingweiPro is up on port 8888"; exit 0; fi
    sleep 1
  done
  echo "JingweiPro did not answer on port 8888" >&2
  sudo systemctl --no-pager status zitie | tail -15 >&2
  exit 1'
