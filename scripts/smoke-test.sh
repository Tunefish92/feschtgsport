#!/bin/bash
# Starts an image the way a user would and checks what only a running container shows.
# Asks no chain for anything (--no-schedule) and removes its container and volume again.
#
#   scripts/smoke-test.sh feschtgsport:dev
set -euo pipefail

IMAGE="${1:?usage: smoke-test.sh IMAGE}"
NAME="feschtgsport-smoke-$$"
PASSWORD='smoke $test "#1'
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true; docker volume rm "$NAME" >/dev/null 2>&1 || true' EXIT

# Starts the container on a free port of this machine; extra arguments go to docker run.
start() {
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker run -d --name "$NAME" -p 127.0.0.1::8080 -v "$NAME:/data" "$@" "$IMAGE" serve --no-schedule >/dev/null
    URL="http://$(docker port "$NAME" 8080 | head -n 1)"
    for _ in $(seq 1 60); do
        if curl -fsS "$URL/api/health" >/dev/null 2>&1; then
            return 0
        fi
        sleep 0.5
    done
    docker logs "$NAME"
    echo "the app did not start" >&2
    return 1
}

# Ends the test with a message when the command fails.
check() {
    local what="$1"
    shift
    if "$@"; then
        echo "ok    $what"
    else
        echo "FAIL  $what" >&2
        docker logs "$NAME" >&2
        exit 1
    fi
}

# True when the admin login answers with this status. $1 = password, $2 = status.
login_gives() {
    local body
    body="$(python3 -c 'import json, sys; print(json.dumps({"password": sys.argv[1]}))' "$1")"
    [ "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -H 'X-Feschtgsport: 1' \
        -d "$body" "$URL/api/admin/login")" = "$2" ]
}

docker volume create "$NAME" >/dev/null # belongs to root, like a folder Docker has created

start
check "the page is part of the image" grep -q 'id="root"' <(curl -fsS "$URL/")
check "the API description is there" curl -fsS -o /dev/null "$URL/swagger/swagger-ui-bundle.js"
check "PDF.js finds its decoders" curl -fsS -o /dev/null "$URL/pdfjs/LICENSE"
check "no admin area without a password" login_gives "" 503
check "the app doesn't run as root" test "$(docker exec "$NAME" stat -c '%u' /proc/1)" = 1000
check "the data folder belongs to the app" test "$(docker exec "$NAME" stat -c '%u:%g' /data/feschtgsport.db)" = 1000:1000

start -e PUID=99 -e PGID=100 -e "FESCHTGSPORT_ADMIN_PASSWORD=$PASSWORD" \
    --read-only --tmpfs /tmp --cap-drop ALL --cap-add CHOWN --cap-add SETUID --cap-add SETGID --cap-add DAC_OVERRIDE \
    --security-opt no-new-privileges:true
check "another owner takes over the data" test "$(docker exec "$NAME" stat -c '%u:%g' /data/feschtgsport.db)" = 99:100
check "the admin password works" login_gives "$PASSWORD" 200
check "a wrong one doesn't" login_gives "nope" 401
for _ in $(seq 1 45); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$NAME")" = healthy ] && break
    sleep 1
done
check "Docker calls it healthy" test "$(docker inspect -f '{{.State.Health.Status}}' "$NAME")" = healthy
check "the command line works in the container" grep -q billa-flugblatt <(docker exec "$NAME" feschtgsport sources)
check "it stops by itself" test "$(docker stop -t 9 "$NAME" >/dev/null; docker inspect -f '{{.State.ExitCode}}' "$NAME")" != 137
echo "All good."
