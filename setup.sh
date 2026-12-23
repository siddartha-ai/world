#!/usr/bin/env bash
# Set up and start WorldNexus on this computer with one command:
#
#   ./setup.sh             # create .env if there is none, build, migrate, start, fetch first data
#   ./setup.sh --no-data   # the same, with every data source left off
#   ./setup.sh --env-only  # only create .env, to read or change it before starting
#
# Needs Docker with Compose v2 (Docker Desktop on macOS and Windows/WSL).
# Safe to run again, for example after `git pull`: an existing .env is never
# changed, and your data is kept.
#
# Must keep working in bash 3.2, the version macOS ships. Tests: scripts/test-setup.sh.
set -euo pipefail

cd "$(dirname "$0")"

DATA=yes
START=yes
for arg in "$@"; do
    case "$arg" in
        --no-data) DATA=no ;;
        --env-only) START=no ;;
        -h | --help)
            sed -n '2,/^#$/p;/^#   /p' "$0" | sed 's/^# \{0,1\}//' | awk '!seen[$0]++'
            exit 0
            ;;
        *)
            echo "Unknown option: $arg (see ./setup.sh --help)" >&2
            exit 2
            ;;
    esac
done

say() { printf '\n==> %s\n' "$*"; }
fail() {
    printf '\nSetup stopped: %s\n' "$1" >&2
    shift
    for line in "$@"; do printf '  %s\n' "$line" >&2; done
    exit 1
}

check_docker() {
    command -v docker > /dev/null 2>&1 || fail "Docker is not installed." \
        "Install Docker Desktop from https://www.docker.com/products/docker-desktop/ and start it once." \
        "On Windows, also turn on your Linux distribution in Docker Desktop under" \
        "Settings > Resources > WSL integration. Then run ./setup.sh again."

    local error version major minor
    if ! error=$(docker info 2>&1 > /dev/null); then
        case "$error" in
            *"permission denied"*)
                fail "your user is not allowed to use Docker." \
                    "Run: sudo usermod -aG docker \"\$USER\"  then log out and in, and run ./setup.sh again."
                ;;
        esac
        fail "Docker is installed but not running." \
            "Start Docker Desktop (on Linux: sudo systemctl start docker), wait until it says" \
            "it is running, then run ./setup.sh again."
    fi

    # docker-compose.yml uses `env_file` with `required: false`, added in Compose 2.24.
    version=$(docker compose version --short 2> /dev/null || true)
    version=${version#v}
    major=${version%%.*}
    minor=${version#*.}
    minor=${minor%%.*}
    case "$major$minor" in
        '' | *[!0-9]*) fail "Docker Compose v2 is missing." "Update Docker Desktop, or install the docker-compose-plugin package." ;;
    esac
    if [ "$major" -lt 2 ] || { [ "$major" -eq 2 ] && [ "$minor" -lt 24 ]; }; then
        fail "Docker Compose $version is too old; WorldNexus needs 2.24 or newer." "Update Docker Desktop and run ./setup.sh again."
    fi
}

listening() { (exec 3<> "/dev/tcp/$1/$2") 2> /dev/null; }

# Is a host port taken? Look for a listener first, then let Docker try to publish
# the port: inside WSL, only Docker can see programs that run on Windows.
port_taken() {
    local output
    if listening 127.0.0.1 "$1" || listening ::1 "$1"; then return 0; fi
    if output=$(docker run --rm --publish "127.0.0.1:$1:80" --entrypoint true "$PROBE_IMAGE" 2>&1); then return 1; fi
    case "$output" in
        *"already allocated"* | *"already in use"* | *"ports are not available"*) return 0 ;;
    esac
    return 1 # some other Docker problem: starting the services will report it
}

# free_port NAME DEFAULT: sets PORT to the default, or to the next free port after it.
free_port() {
    PORT=$2
    while port_taken "$PORT"; do
        PORT=$((PORT + 1))
        [ "$PORT" -le $(($2 + 50)) ] || fail "no free port for $1 between $2 and $(($2 + 50))."
    done
    [ "$PORT" = "$2" ] || echo "  Port $2 is in use, so $1=$PORT"
}

create_env() {
    # A database volume without its .env means its password is unknown here, and a
    # new random password would not open it.
    if docker volume inspect worldnexus_db-data > /dev/null 2>&1; then
        fail "this computer already has a WorldNexus database, but this folder has no .env." \
            "If you have another WorldNexus folder, use that one, or copy its .env here." \
            "To start over and DELETE the stored events, run these, then ./setup.sh again:" \
            "  docker rm -f \$(docker ps -aq --filter label=com.docker.compose.project=worldnexus)" \
            "  docker volume rm worldnexus_db-data"
    fi

    say "Creating .env (random database password, free ports)"
    PROBE_IMAGE=$(sed -n 's/^ *image: *\(redis:[^ ]*\).*/\1/p' docker-compose.yml | head -n 1)
    docker image inspect "$PROBE_IMAGE" > /dev/null 2>&1 || docker pull --quiet "$PROBE_IMAGE" > /dev/null \
        || fail "could not download $PROBE_IMAGE." "Check your internet connection and run ./setup.sh again."

    local postgres_port redis_port api_port web_port password
    free_port POSTGRES_PORT 5432 && postgres_port=$PORT
    free_port REDIS_PORT 6379 && redis_port=$PORT
    free_port API_PORT 8000 && api_port=$PORT
    free_port WEB_PORT 5173 && web_port=$PORT
    password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')

    # Written to a temporary file first (mktemp makes it readable by you only), so that
    # an interrupted run leaves no half .env.
    TMP_ENV=$(mktemp .env.setup.XXXXXX)
    trap 'rm -f "$TMP_ENV"' EXIT
    # Turn on every data source that works without an API key (one that needs a key
    # has a PROVIDER_<SLUG>_API_KEY line in .env.example).
    awk -v data="$DATA" '
        NR == FNR {
            if (match($0, /PROVIDER_[A-Z0-9_]+_API_KEY=/)) needs_key[substr($0, RSTART, RLENGTH - 9)] = 1
            next
        }
        data == "yes" && /^PROVIDER_[A-Z0-9_]+_ENABLED=false/ {
            name = $0
            sub(/_ENABLED=.*/, "", name)
            if (!(name in needs_key)) sub(/=false/, "=true")
        }
        { print }
    ' .env.example .env.example | sed \
        -e "s/change-me-locally/$password/g" \
        -e "s/^POSTGRES_PORT=.*/POSTGRES_PORT=$postgres_port/" \
        -e "s/^REDIS_PORT=.*/REDIS_PORT=$redis_port/" \
        -e "s/^API_PORT=.*/API_PORT=$api_port/" \
        -e "s/^WEB_PORT=.*/WEB_PORT=$web_port/" \
        -e "/^DATABASE_URL=/s/localhost:5432/localhost:$postgres_port/" \
        -e "/^REDIS_URL=/s/localhost:6379/localhost:$redis_port/" \
        -e "/^CORS_ALLOW_ORIGINS=/s/localhost:5173/localhost:$web_port/" \
        > "$TMP_ENV"
    # `ln` refuses to replace a file, whatever appeared here in the meantime.
    ln "$TMP_ENV" .env 2> /dev/null || { [ ! -e .env ] && mv "$TMP_ENV" .env; } \
        || fail "a .env appeared while setup was running; it was left alone." "Run ./setup.sh again to use it."
    rm -f "$TMP_ENV"

    if [ "$DATA" = yes ]; then
        echo "  Data sources that need no key are on:"
        sed -n 's/^PROVIDER_\([A-Z0-9_]*\)_ENABLED=true.*/    \1/p' .env | tr 'A-Z_' 'a-z-'
        echo "  Open-Meteo's free weather data is for non-commercial use only. For commercial use,"
        echo "  set its PROVIDER_OPEN_METEO*_ENABLED lines in .env to false. Terms: docs/data-sources/"
    fi
}

start_failed() {
    fail "$1" \
        "The reason is in the messages above. If a port is \"already allocated\" or \"in use\"," \
        "change that port in .env (for example POSTGRES_PORT=5433) and run ./setup.sh again." \
        "Your .env is kept. Other problems: docs/troubleshooting.md"
}

env_value() { sed -n "s/^$1=\([^ #]*\).*/\1/p" .env | tail -n 1; }

check_docker

if [ -e .env ]; then
    say "Using your existing .env (not changed)"
else
    create_env
fi

if [ "$START" = no ]; then
    say "Done. Start WorldNexus with ./setup.sh"
    exit 0
fi

say "Building (the first time takes several minutes)"
docker compose build || start_failed "the build failed."

say "Preparing the database"
docker compose up --detach --wait db redis || start_failed "the database did not start."
docker compose run --rm --no-deps api alembic upgrade head || start_failed "the database could not be prepared."

say "Starting WorldNexus"
docker compose up --detach --wait --renew-anon-volumes || start_failed "a service did not start."

if grep -Eq '^PROVIDER_[A-Z0-9_]+_ENABLED=true' .env && [ "$DATA" = yes ]; then
    say "Fetching the first events"
    # Not fatal: a source can be down, and the background services keep trying.
    if docker compose run --rm --no-deps api python -m worldnexus.ingest run --all > /dev/null 2>&1; then
        echo "  Done."
    else
        echo "  Not every source answered. WorldNexus keeps trying in the background."
        echo "  Details: docker compose run --rm api python -m worldnexus.ingest run --all"
    fi
fi

web_port=$(env_value WEB_PORT)
api_port=$(env_value API_PORT)
cat << DONE

  WorldNexus is running.

  Open:         http://localhost:${web_port:-5173}
  API docs:     http://localhost:${api_port:-8000}/api/v1/docs
  Stop:         docker compose down      (your data is kept)
  Start again:  ./setup.sh               (also after git pull)
  Settings:     .env                     (docs/configuration.md)
DONE
