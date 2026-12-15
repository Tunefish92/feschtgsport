#!/bin/bash
# Installs, updates or rolls back Feschtgsport on Unraid from the image in this folder
# (feschtgsport-image.tar.gz).
#
#   bash install.sh               # first time: install; later: update (same as "update")
#   bash install.sh update        # back up, load the new image, recreate, check that all data is there
#   bash install.sh rollback      # back to the previous image and the last update backup
#   bash install.sh backup        # full backup now (the page is away for a few seconds)
#   bash install.sh backups       # list the backups
#   bash install.sh restore [FILE]   # put a backup back (default: the newest full backup)
#   bash install.sh password      # set a new admin password
#   PORT=8098 bash install.sh     # another port (remembered for later updates)
#
# One container, "feschtgsport": the page, the admin area and the schedules.
#
# Data (database, leaflet covers) lies in /mnt/user/appdata/feschtgsport. The admin password is in
# /mnt/user/appdata/feschtgsport-secrets/admin.env, readable by root only and never printed. The
# rest is configured in the admin area.
#
# Before an update the app is stopped and its data folder is saved to
# /mnt/user/appdata/feschtgsport-backups (the last 5 are kept). If the new version doesn't come up
# or articles are missing afterwards, the script goes back to the previous version by itself.
#
# "backup" saves the data folder and the secrets folder to /mnt/user/webserverbackup/feschtgsport
# (NIGHTLY=... for another folder; the last 14 are kept). Run it every night with the User Scripts
# plugin; see README.txt.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DATA="${DATA:-/mnt/user/appdata/feschtgsport}"
SECRETS="${SECRETS:-/mnt/user/appdata/feschtgsport-secrets}"
BACKUPS="${BACKUPS:-/mnt/user/appdata/feschtgsport-backups}"
NIGHTLY="${NIGHTLY:-/mnt/user/webserverbackup/feschtgsport}"
SITE="feschtgsport"
IMAGE="feschtgsport"
ARCHIVE="feschtgsport-image.tar.gz"
DATABASE="feschtgsport.db"
KEEP_BACKUPS=5
KEEP_NIGHTLY=14
MIN_PASSWORD=12

# The port: the one given, else the one used last time, else 8097.
GIVEN_PORT="${PORT:-}"
SAVED_PORT="$(cat "$SECRETS/port" 2>/dev/null || true)"
PORT="${GIVEN_PORT:-${SAVED_PORT:-8097}}"

# The server's time zone (Unraid keeps it in ident.cfg), so times in the log are local.
TIME_ZONE="${TZ:-$(tr -d '\r' 2>/dev/null </boot/config/ident.cfg | sed -n 's/^timeZone="\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' | head -n 1 || true)}"
TIME_ZONE="${TIME_ZONE:-Etc/UTC}"

# The server's LAN address, for the icon and the hints.
SERVER_IP="$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for (i = 1; i <= NF; i++) if ($i == "src") print $(i + 1)}')"
ICON="http://${SERVER_IP}:${PORT}/icons/icon-192.png"

# Prints a step.
step() {
  echo "==> $*"
}

# Stops with a message.
fail() {
  echo "ERROR: $*" >&2
  exit 1
}

# True when a container with this name exists (running or not).
container_exists() {
  docker container inspect "$1" >/dev/null 2>&1
}

# True when the app's container is running.
site_running() {
  [ "$(docker container inspect -f '{{.State.Running}}' "$SITE" 2>/dev/null)" = "true" ]
}

# Loads the image from the tarball next to this script.
load_image() {
  [ -f "$HERE/$ARCHIVE" ] || fail "$ARCHIVE is missing next to install.sh"
  step "Loading the image (takes a moment) ..."
  docker load -i "$HERE/$ARCHIVE"
}

# Asks twice for an admin password and writes it into admin.env. The password is never shown.
# Docker reads the file as it is: no quotes, $ and # are kept.
ask_password() {
  local password again
  [ -t 0 ] || fail "no admin password yet and nobody to ask: run this in a terminal"
  while true; do
    read -r -s -p "Password for the admin area (at least $MIN_PASSWORD characters): " password
    echo
    read -r -s -p "Once more: " again
    echo
    if [ "$password" != "$again" ]; then
      echo "The two differ. Again."
    elif [ "${#password}" -lt "$MIN_PASSWORD" ]; then
      echo "Too short. Again."
    else
      break
    fi
  done
  (umask 077 && printf '# Change it with: bash install.sh password\nFESCHTGSPORT_ADMIN_PASSWORD=%s\n' "$password" > "$SECRETS/admin.env.new")
  mv "$SECRETS/admin.env.new" "$SECRETS/admin.env"
}

# True when admin.env holds an admin password that is long enough.
has_password() {
  local line
  line="$(grep '^FESCHTGSPORT_ADMIN_PASSWORD=' "$SECRETS/admin.env" 2>/dev/null | tail -n 1 || true)"
  line="${line#FESCHTGSPORT_ADMIN_PASSWORD=}"
  [ "${#line}" -ge "$MIN_PASSWORD" ]
}

# Creates the folders (once; kept for updates) and asks for the password when there is none.
prepare() {
  mkdir -p "$DATA" "$SECRETS" "$BACKUPS"
  chmod 700 "$SECRETS"
  echo "$PORT" > "$SECRETS/port"
  has_password || ask_password
}

# (Re)creates the container from the :local image.
create_container() {
  docker rm -f "$SITE" >/dev/null 2>&1 || true
  # Read-only program files, only the capabilities the start script needs to hand /data to
  # 99:100 (Unraid's nobody:users) and drop root.
  docker run -d \
    --name "$SITE" \
    --restart unless-stopped \
    --read-only --tmpfs /tmp \
    --cap-drop ALL --cap-add CHOWN --cap-add SETUID --cap-add SETGID --cap-add DAC_OVERRIDE \
    --security-opt no-new-privileges:true \
    -p "${PORT}:8080" \
    --env-file "$SECRETS/admin.env" \
    -e PUID=99 -e PGID=100 \
    -e TZ="$TIME_ZONE" \
    -v "${DATA}:/data" \
    --label net.unraid.docker.webui="http://[IP]:[PORT:8080]/" \
    --label net.unraid.docker.icon="$ICON" \
    "$IMAGE:local" >/dev/null
}

# Waits until the site answers and its database can be read (2 minutes at most; schema changes
# run at start).
wait_healthy() {
  step "Waiting for Feschtgsport to start ..."
  for _ in $(seq 1 120); do
    if curl -fsS "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1 \
      && curl -fsS -o /dev/null "http://127.0.0.1:${PORT}/" 2>/dev/null; then
      return 0
    fi
    # A container that gave up (no password, broken settings) will not come back by waiting.
    case "$(docker container inspect -f '{{.State.Status}}' "$SITE" 2>/dev/null)" in
      exited | restarting | dead | "") return 1 ;;
    esac
    sleep 1
  done
  return 1
}

# Runs a shell command as root in a throwaway container (no network) with the data folder at
# /data, a backup folder at /backups and the secrets at /secrets (read-only), so it works whoever
# owns the files. $1 = the backup folder, $2 = the command.
in_data() {
  mkdir -p "$1"
  docker run --rm --network none --user 0:0 --entrypoint sh \
    -v "$DATA:/data" -v "$1:/backups" -v "$SECRETS:/secrets:ro" \
    "$IMAGE:local" -c "$2"
}

# Prints how many articles and prices the database holds; an update may only add to them.
counts() {
  in_data "$BACKUPS" "python -c \"
import sqlite3
db = sqlite3.connect('/data/$DATABASE')
print(*(db.execute('select count(*) from ' + table).fetchone()[0] for table in ('products', 'prices')))\""
}

# True when neither number has become smaller. $1 $2 = before, $3 $4 = after.
enough() {
  [ "$#" = 4 ] && [ "$3" -ge "$1" ] && [ "$4" -ge "$2" ]
}

# Saves the data folder while the app is stopped. Sets LAST_BACKUP to the file's name.
backup() {
  local name
  name="feschtgsport-$(date +%Y%m%d-%H%M%S).tar.gz"
  step "Backing up the database to $BACKUPS/$name ..."
  in_data "$BACKUPS" "tar -czf /backups/$name -C / data && chmod 600 /backups/$name \
    && ls -1t /backups/feschtgsport-*.tar.gz | tail -n +$((KEEP_BACKUPS + 1)) | xargs -r rm -f"
  LAST_BACKUP="$name"
}

# Puts the data folder of a backup back. $1 = folder, $2 = file name (default: the newest there).
# The archive is read completely before anything is deleted.
restore_backup() {
  local folder="$1"
  local name="${2:-$(ls -1t "$folder" 2>/dev/null | grep '^feschtgsport-.*\.tar\.gz$' | head -n 1 || true)}"
  [ -n "$name" ] && [ -f "$folder/$name" ] || fail "no backup found in $folder"
  step "Restoring $folder/$name ..."
  in_data "$folder" "tar -tzf /backups/$name >/dev/null \
    && find /data -mindepth 1 -delete \
    && tar -xzf /backups/$name -C / data"
}

# Full backup now: stops the app for a few seconds (so the database is closed cleanly), saves the
# data folder and the secrets folder into one archive, checks it and starts the app again.
full_backup() {
  local name was_running=0
  container_exists "$SITE" || fail "Feschtgsport isn't installed yet"
  name="feschtgsport-$(date +%Y%m%d-%H%M%S).tar.gz"
  step "Backing up everything to $NIGHTLY/$name ..."
  if site_running; then
    was_running=1
    docker stop -t 30 "$SITE" >/dev/null
    trap 'docker start "$SITE" >/dev/null 2>&1 || true' EXIT
  fi
  in_data "$NIGHTLY" "tar -czf /backups/$name.part -C / data secrets && tar -tzf /backups/$name.part >/dev/null \
    && chmod 600 /backups/$name.part && mv /backups/$name.part /backups/$name \
    && ls -1t /backups/feschtgsport-*.tar.gz | tail -n +$((KEEP_NIGHTLY + 1)) | xargs -r rm -f"
  trap - EXIT
  if [ "$was_running" = "1" ]; then
    docker start "$SITE" >/dev/null
    wait_healthy || fail "Feschtgsport didn't come back after the backup - see: docker logs $SITE"
  fi
  echo "Saved: $NIGHTLY/$name"
}

# Lists the backups of both kinds.
list_backups() {
  echo "Full backups ($NIGHTLY):"
  (ls -1t "$NIGHTLY" 2>/dev/null | grep '^feschtgsport-.*\.tar\.gz$' || echo "none") | sed 's/^/  /'
  echo "Copies made before updates ($BACKUPS):"
  (ls -1t "$BACKUPS" 2>/dev/null | grep '^feschtgsport-.*\.tar\.gz$' || echo "none") | sed 's/^/  /'
}

# Puts the saved secrets back when the secrets folder lost them (new server, deleted appdata).
# $1 = folder, $2 = name of a full backup. Copies made before updates hold no secrets.
restore_secrets() {
  [ -s "$SECRETS/admin.env" ] && return 0
  mkdir -p "$SECRETS"
  chmod 700 "$SECRETS"
  docker run --rm --network none --user 0:0 --entrypoint sh \
    -v "$SECRETS:/secrets" -v "$1:/backups:ro" "$IMAGE:local" \
    -c "tar -xzf /backups/$2 -C / secrets" 2>/dev/null || true
  [ -s "$SECRETS/admin.env" ] || return 0
  echo "Settings and secrets put back from the backup."
  # The port that was in use comes back with them, unless another one was asked for.
  if [ -z "$GIVEN_PORT" ] && [ -s "$SECRETS/port" ]; then
    PORT="$(cat "$SECRETS/port")"
    ICON="http://${SERVER_IP}:${PORT}/icons/icon-192.png"
  fi
}

# Puts a backup back: a quick copy of the current state first, then the backup; if Feschtgsport
# doesn't come up afterwards, the quick copy goes back in. $1 = file name in the full backups or
# in the update copies (default: the newest full backup).
restore() {
  local name="${1:-}" folder="$NIGHTLY"
  if [ -n "$name" ] && [ ! -f "$NIGHTLY/$name" ] && [ -f "$BACKUPS/$name" ]; then
    folder="$BACKUPS"
  fi
  if [ -z "$name" ]; then
    name="$(ls -1t "$NIGHTLY" 2>/dev/null | grep '^feschtgsport-.*\.tar\.gz$' | head -n 1 || true)"
  fi
  [ -n "$name" ] && [ -f "$folder/$name" ] || fail "no such backup (bash $0 backups lists them)"
  # A new server: the image first (the restore runs in it), then the saved secrets.
  docker image inspect "$IMAGE:local" >/dev/null 2>&1 || load_image
  restore_secrets "$folder" "$name"
  prepare
  LAST_BACKUP=""
  docker stop -t 30 "$SITE" >/dev/null 2>&1 || true
  if [ -s "$DATA/feschtgsport.db" ]; then
    backup
  fi
  restore_backup "$folder" "$name"
  create_container
  if ! wait_healthy; then
    echo "Feschtgsport doesn't start with the restored data (docker logs $SITE shows why)." >&2
    if [ -n "$LAST_BACKUP" ]; then
      docker stop -t 30 "$SITE" >/dev/null 2>&1 || true
      restore_backup "$BACKUPS" "$LAST_BACKUP"
      docker start "$SITE" >/dev/null
      wait_healthy && echo "Back on the data from before the restore."
    fi
    exit 1
  fi
  echo "Restored.${LAST_BACKUP:+ The data from before is in $BACKUPS/$LAST_BACKUP.}"
}

# Goes back to the image saved as :previous and the newest update copy (or the one named in $1).
rollback() {
  docker image inspect "$IMAGE:previous" >/dev/null 2>&1 || fail "there is no previous version to go back to"
  step "Going back to the previous version ..."
  docker rm -f "$SITE" >/dev/null 2>&1 || true
  # The known-good image first: the restore below runs in a container of it.
  docker tag "$IMAGE:previous" "$IMAGE:local"
  restore_backup "$BACKUPS" "${1:-}"
  prepare
  create_container
  wait_healthy || fail "the previous version doesn't start either - see: docker logs $SITE"
  echo "Back on the previous version; the data is as it was before the update."
}

# Sets a new admin password and restarts the app with it.
password() {
  container_exists "$SITE" || fail "Feschtgsport isn't installed yet"
  ask_password
  create_container
  wait_healthy || fail "Feschtgsport didn't start - see: docker logs $SITE"
  echo "The new admin password is set."
}

# Prints where the page is and what comes next.
summary() {
  echo
  echo "Done. Feschtgsport runs at http://${SERVER_IP}:${PORT} and shows up in the Docker tab."
  echo "Postcode, schedules and sources: http://${SERVER_IP}:${PORT}/verwaltung"
  echo "Backups: bash $0 backup   (every night: README.txt, \"Backups\")"
}

# First installation.
install() {
  if ss -ltn 2>/dev/null | grep -q ":${PORT} "; then
    fail "port ${PORT} is already used. Start again with another one, e.g.: PORT=8098 bash $0"
  fi
  load_image
  step "Folders and the admin password ..."
  prepare
  step "Creating the container ..."
  create_container
  if ! wait_healthy; then
    docker logs --tail 20 "$SITE" >&2 || true
    fail "Feschtgsport didn't start - see: docker logs $SITE"
  fi
  summary
}

# Update: backup, new image, recreate, check the data; back to the previous version on trouble.
update() {
  local before after missing
  [ -s "$DATA/feschtgsport.db" ] || fail "no database in $DATA - nothing to update (use: bash $0 install)"

  step "Stopping the app (closes the database cleanly) ..."
  docker stop -t 30 "$SITE" >/dev/null 2>&1 || true
  # Anything failing before the new version runs: start the old one again and stop here.
  trap 'echo "Update stopped; the old version keeps running." >&2; docker start "$SITE" >/dev/null 2>&1 || true' ERR
  before="$(counts)"
  backup

  # Keep the running version for a rollback.
  docker image inspect "$IMAGE:local" >/dev/null 2>&1 && docker tag "$IMAGE:local" "$IMAGE:previous"

  load_image
  prepare
  trap - ERR
  step "Recreating the container with the new version ..."
  # A new image that cannot even be started must lead to the rollback too, not end the script.
  if ! create_container || ! wait_healthy; then
    echo "The new version doesn't start (docker logs $SITE shows why)." >&2
    docker logs --tail 30 "$SITE" >&2 || true
    rollback "$LAST_BACKUP"
    exit 1
  fi

  step "Checking that all data is still there ..."
  after="$(counts)"
  # shellcheck disable=SC2086  # two numbers each
  if ! enough $before $after; then
    echo "Articles and prices before the update: $before, after: ${after:-none}" >&2
    rollback "$LAST_BACKUP"
    exit 1
  fi
  echo "Articles and prices before the update: $before, after: $after"
  summary
}

MODE="${1:-}"
if [ -z "$MODE" ]; then
  if container_exists "$SITE" || [ -s "$DATA/feschtgsport.db" ]; then
    MODE="update"
  else
    MODE="install"
  fi
fi

case "$MODE" in
  install) install ;;
  update) update ;;
  rollback) rollback ;;
  backup) full_backup ;;
  backups) list_backups ;;
  restore) restore "${2:-}" ;;
  password) password ;;
  *) fail "unknown mode '$MODE' (install, update, rollback, backup, backups, restore or password)" ;;
esac

# Free the space of replaced images (the :previous one stays for a rollback).
docker image prune -f >/dev/null 2>&1 || true
