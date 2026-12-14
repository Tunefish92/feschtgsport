#!/bin/sh
# Starts Feschtgsport as an unprivileged user that owns the data folder.
#
# A host folder bind-mounted to /data is often owned by root (Docker creates missing folders as
# root) or by the host's own user (Unraid's appdata is 99:100). Started as root, this script hands
# the folder to PUID:PGID and drops to that user. Started as non-root (docker run --user,
# rootless), the app runs as it is and the folder must already be writable.
set -e

export HOME=/tmp

if [ "$(id -u)" = "0" ]; then
    DATA="$(dirname "$FESCHTGSPORT_DB")"
    mkdir -p "$DATA"
    # The whole tree only when something in it isn't ours yet (first start, changed PUID, a
    # database made by the older image, which ran as root).
    if [ -n "$(find "$DATA" -maxdepth 1 \( ! -user "$PUID" -o ! -group "$PGID" \) -print -quit)" ]; then
        echo "Setting owner of $DATA to $PUID:$PGID"
        chown -R "$PUID:$PGID" "$DATA"
    fi
    exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups feschtgsport "$@"
fi

exec feschtgsport "$@"
