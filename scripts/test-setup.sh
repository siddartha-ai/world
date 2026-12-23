#!/usr/bin/env bash
# Tests of ./setup.sh with a stand-in for docker: nothing is built or started.
#
#   scripts/test-setup.sh
#
# CI runs this in bash 3.2 (macOS's version) and also runs the real ./setup.sh.
set -euo pipefail

REPO=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

mkdir "$WORK/bin"
cat > "$WORK/bin/docker" << 'STUB'
#!/usr/bin/env bash
echo "docker $*" >> "$STUB_LOG"
case "$1 ${2:-}" in
    "info "*) [ "${STUB_DOWN:-}" = "" ] || { echo "Cannot connect to the Docker daemon" >&2; exit 1; } ;;
    "compose version") echo "${STUB_COMPOSE:-v5.1.0}" ;;
    "compose up") [ "${STUB_UP_FAILS:-}" = "" ] || exit 1 ;;
    "volume inspect") [ "${STUB_VOLUME:-}" != "" ] || exit 1 ;;
    "run --rm")
        for port in ${STUB_BUSY:-}; do
            case "$*" in *"127.0.0.1:$port:"*) echo "Bind for 127.0.0.1:$port failed: port is already allocated" >&2; exit 125 ;; esac
        done
        ;;
esac
STUB
chmod +x "$WORK/bin/docker"
export STUB_LOG="$WORK/docker.log"

failures=0
check() { # check DESCRIPTION COMMAND...
    local name=$1
    shift
    if "$@" > /dev/null 2>&1; then echo "ok    $name"; else
        echo "FAIL  $name"
        failures=$((failures + 1))
    fi
}
lacks() { ! grep -q "$@"; }

fresh() { # a folder like a new clone, with one provider that needs a key
    rm -rf "$WORK/app"
    mkdir "$WORK/app"
    cp "$REPO/setup.sh" "$REPO/.env.example" "$REPO/docker-compose.yml" "$WORK/app/"
    printf '%s\n' 'PROVIDER_NEEDS_KEY_ENABLED=false' '# PROVIDER_NEEDS_KEY_API_KEY=' >> "$WORK/app/.env.example"
    : > "$STUB_LOG"
    cd "$WORK/app"
}
setup() { PATH="$WORK/bin:$PATH" "$BASH" ./setup.sh "$@" > "$WORK/out" 2>&1; }
fails() { ! setup "$@"; }

# Whether 5432 etc. are free on the machine running the tests does not matter:
# expectations use ports the stub reports as busy, or compare values in .env.
value() { sed -n "s/^$1=//p" .env; }

fresh
check "new folder: succeeds" setup
password=$(value POSTGRES_PASSWORD)
check "random password" test "${#password}" -eq 48
check "no placeholder password left" lacks change-me-locally .env
check "DATABASE_URL has the password and port" test "$(value DATABASE_URL)" = \
    "postgresql+psycopg://worldnexus:$password@localhost:$(value POSTGRES_PORT)/worldnexus"
check "CORS origin follows WEB_PORT" test "$(value CORS_ALLOW_ORIGINS)" = "http://localhost:$(value WEB_PORT)"
check "keyless sources are on" grep -q '^PROVIDER_GDELT_EVENTS_ENABLED=true' .env
check "sources that need a key stay off" grep -q '^PROVIDER_NEEDS_KEY_ENABLED=false' .env
check "only the owner can read .env" test "$(ls -l .env | cut -c1-10)" = "-rw-------"
check "no temporary file left" test -z "$(ls -d .env.setup.* 2> /dev/null)"
check "same variables as .env.example" test \
    "$(grep -Eo '^[A-Z0-9_]+=' .env)" = "$(grep -Eo '^[A-Z0-9_]+=' .env.example)"
check "migrates before starting everything" test \
    "$(grep -n 'alembic upgrade head' "$STUB_LOG" | cut -d: -f1)" -lt \
    "$(grep -n 'renew-anon-volumes' "$STUB_LOG" | cut -d: -f1)"
check "fetches first data" grep -q 'worldnexus.ingest run --all' "$STUB_LOG"
check "prints the address" grep -q "http://localhost:$(value WEB_PORT)" "$WORK/out"

cp .env "$WORK/before"
check "second run: succeeds" setup
check "second run: .env unchanged" cmp .env "$WORK/before"

fresh
printf 'POSTGRES_PASSWORD=mine\nWEB_PORT=5999\n' > .env
cp .env "$WORK/before"
STUB_VOLUME=1 check "existing .env and database: succeeds" setup
check "existing .env unchanged" cmp .env "$WORK/before"
check "prints the port from .env" grep -q 'http://localhost:5999' "$WORK/out"
STUB_UP_FAILS=1 check "failed start: stops" fails
check "failed start: .env unchanged" cmp .env "$WORK/before"

fresh
STUB_BUSY="$(seq 5432 5434) 5173 5174" check "busy ports: succeeds" setup
check "moves past busy ports" test "$(value POSTGRES_PORT)" -ge 5435 -a "$(value WEB_PORT)" -ge 5175
check "addresses follow the new ports" grep -q "@localhost:$(value POSTGRES_PORT)/" .env

fresh
check "--no-data: succeeds" setup --no-data
check "--no-data: every source stays off" lacks '^PROVIDER_.*_ENABLED=true' .env
check "--no-data: fetches nothing" lacks 'worldnexus.ingest' "$STUB_LOG"

fresh
check "--env-only: succeeds" setup --env-only
check "--env-only: starts nothing" lacks -E 'compose (build|up|run)' "$STUB_LOG"

fresh
STUB_DOWN=1 check "Docker not running: stops" fails
check "Docker not running: says so" grep -q 'not running' "$WORK/out"
STUB_COMPOSE=2.20.3 check "old Compose: stops" fails
STUB_VOLUME=1 check "database without its .env: stops" fails
check "database without its .env: explains" grep -q 'already has a WorldNexus database' "$WORK/out"
check "unknown option: stops" fails --nope
check "no .env after any of these" test ! -e .env
check "--help works" setup --help
check "--help lists the options" grep -q -- '--env-only' "$WORK/out"

echo
[ "$failures" -eq 0 ] || { echo "$failures failed"; exit 1; }
echo "All passed"
