#!/usr/bin/env bash
# Sumptus — host side of the update button (Docker installs from a git clone).
#
# The container has no access to Docker: it only writes the wanted version in
# data/update/request. This script, run every minute by root's cron, reads it,
# moves the clone to that release and rebuilds the container. If the new
# version does not answer, the previous one is put back.
#
#   sudo crontab -e
#   * * * * * /path/to/Sumptus/scripts/update.sh >> /var/log/sumptus-update.log 2>&1
#
# COMPOSE_FILE=docker-compose.lan.yml   compose file used by this install
set -euo pipefail
export PATH="$PATH:/usr/local/bin:/usr/bin:/bin"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.lan.yml}"
DIR="$ROOT/data/update"
WAIT_TRIES="${WAIT_TRIES:-30}"

# Everything lives in main(): git may replace this very file while it runs.
main() {
  mkdir -p "$DIR"
  exec 9> "$DIR/lock"
  touch "$DIR/agent"            # tells the app that this script is active
  flock -n 9 || exit 0          # an update is already running

  [ -f "$DIR/request" ] || exit 0
  TAG="$(head -c 64 "$DIR/request" | tr -d '[:space:]')"
  status running ""
  rm -f "$DIR/request"

  # The request comes from an app that may have no password: trust nothing but its format,
  # and only move forward to a tag published in the official repository.
  [[ "$TAG" =~ ^[0-9]{4}\.[0-9]{2}\.[0-9]{3}(-c[0-9]+)?$ ]] || { TAG="?"; fail "Numéro de version invalide"; }
  CURRENT="$(tr -d '[:space:]' < VERSION)"
  if [ "$TAG" = "$CURRENT" ] || [ "$(printf '%s\n' "$TAG" "$CURRENT" | sort -V | tail -n 1)" != "$TAG" ]; then
    fail "La version $CURRENT est déjà installée"
  fi
  [ -z "$(as_owner git status --porcelain --untracked-files=no)" ] \
    || fail "Des fichiers ont été modifiés sur le serveur"

  PREVIOUS="$(as_owner git rev-parse HEAD)"
  log "updating $CURRENT -> $TAG"
  as_owner git fetch --quiet origin "refs/tags/$TAG:refs/tags/$TAG" || fail "Téléchargement impossible"
  move_to "refs/tags/$TAG" || fail "Le dépôt local a divergé de la version publiée"

  if rebuild && healthy "$TAG"; then
    status done ""
    log "now running $TAG"
    return
  fi
  log "$TAG does not work, going back to $CURRENT"
  as_owner git reset --quiet --keep "$PREVIOUS" || fail "Échec, et retour arrière impossible"
  if rebuild && healthy "$CURRENT"; then
    fail "La version $TAG n'a pas démarré, retour à $CURRENT"
  fi
  fail "La version $TAG n'a pas démarré et le retour à $CURRENT a échoué"
}

log() { echo "$(date '+%F %T') $*"; }

# state|tag|message, read by the app
status() {
  printf '%s|%s|%s\n' "$1" "$TAG" "$2" > "$DIR/status.tmp"
  mv "$DIR/status.tmp" "$DIR/status"
}

fail() {
  log "failed: $1"
  status failed "$1"
  exit 1
}

# git runs as the owner of the clone, so root never leaves its files behind.
as_owner() {
  local owner
  owner="$(stat -c %U "$ROOT")"
  if [ "$(id -u)" = 0 ] && [ "$owner" != root ] && [ "$owner" != UNKNOWN ]; then
    runuser -u "$owner" -- "$@"
  else
    "$@"
  fi
}

# On a branch: fast-forward only. On a tag: switch to the new one.
move_to() {
  if as_owner git symbolic-ref -q HEAD > /dev/null; then
    as_owner git merge --quiet --ff-only "$1"
  else
    as_owner git checkout --quiet --detach "$1"
  fi
}

# 9>&-: children must not keep the lock once this script is gone.
rebuild() { docker compose -f "$COMPOSE_FILE" up -d --build 9>&-; }

healthy() {
  local i
  for ((i = 0; i < WAIT_TRIES; i++)); do
    if docker compose -f "$COMPOSE_FILE" exec -T sumptus python -c '
import json, os, sys, urllib.request
url = "http://127.0.0.1:%s/api/health" % os.environ.get("PORT", "8020")
sys.exit(json.load(urllib.request.urlopen(url, timeout=3))["version"] != sys.argv[1])
' "$1" > /dev/null 2>&1 < /dev/null 9>&-; then
      return 0
    fi
    sleep 2
  done
  return 1
}

main "$@"
exit
