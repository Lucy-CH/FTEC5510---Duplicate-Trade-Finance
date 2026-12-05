#!/usr/bin/env bash
# One-shot production deploy for the FTEC5510 duplicate-financing screener.
#
#   ./deploy/deploy.sh            # build + start + verify
#   ./deploy/deploy.sh --no-build # restart with existing images
#
# Safety rules:
#   * refuses to start with placeholder or development passwords in .env.prod
#   * refuses to start if ${APP_PORT} is already taken by anything that is not this
#     stack's own frontend container, and NEVER stops or touches other processes/containers
#   * only ever runs `docker compose` against docker-compose.prod.yml (project ftec5510-prod)
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

ENV_FILE=".env.prod"
COMPOSE_FILE="docker-compose.prod.yml"
PROJECT="ftec5510-prod"
FRONTEND_CONTAINER="ftec5510-prod-frontend"
BACKEND_CONTAINER="ftec5510-prod-backend"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-240}"
BUILD_FLAG="--build"

for arg in "$@"; do
  case "$arg" in
    --no-build) BUILD_FLAG="" ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

red()   { printf '\033[31m%s\033[0m\n' "$*" >&2; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
info()  { printf '\033[36m==> %s\033[0m\n' "$*"; }
die()   { red "ERROR: $*"; exit 1; }

# --- 0. prerequisites ---------------------------------------------------------
command -v docker >/dev/null 2>&1 || die "docker is not installed or not on PATH"
docker compose version >/dev/null 2>&1 || die "'docker compose' (v2 plugin) is required"
command -v curl >/dev/null 2>&1 || die "curl is required for the post-deploy health check"

# --- 1. .env.prod present and sane -------------------------------------------
[[ -f "$ENV_FILE" ]] || die "$ENV_FILE not found. Run: cp .env.prod.example .env.prod && chmod 600 .env.prod, then edit it."

# Read a KEY=VALUE from the env file without executing it (strip optional quotes).
env_value() {
  local key="$1" line
  line="$(grep -E "^[[:space:]]*${key}=" "$ENV_FILE" | tail -n 1 || true)"
  line="${line#*=}"
  line="${line%\"}"; line="${line#\"}"
  line="${line%\'}"; line="${line#\'}"
  printf '%s' "$line"
}

POSTGRES_PASSWORD="$(env_value POSTGRES_PASSWORD)"
LLM_READONLY_PASSWORD="$(env_value LLM_READONLY_PASSWORD)"
LLM_API_KEY="$(env_value LLM_API_KEY)"
APP_PORT="$(env_value APP_PORT)"
APP_PORT="${APP_PORT:-8080}"

check_secret() {
  local name="$1" value="$2"; shift 2
  [[ -n "$value" ]] || die "$name is empty in $ENV_FILE"
  [[ "$value" == *CHANGE_ME* ]] && die "$name still contains the CHANGE_ME placeholder in $ENV_FILE"
  local bad
  for bad in "$@"; do
    [[ "$value" == "$bad" ]] && die "$name uses the development default '$bad'. Set a strong password in $ENV_FILE."
  done
  (( ${#value} >= 12 )) || die "$name must be at least 12 characters"
  return 0
}
check_secret POSTGRES_PASSWORD     "$POSTGRES_PASSWORD"     "ftec_dev_password" "llm_readonly_pw"
check_secret LLM_READONLY_PASSWORD "$LLM_READONLY_PASSWORD" "llm_readonly_pw"   "ftec_dev_password"
[[ "$APP_PORT" =~ ^[0-9]+$ ]] && (( APP_PORT >= 1 && APP_PORT <= 65535 )) || die "APP_PORT='$APP_PORT' is not a valid TCP port"
[[ -n "$LLM_API_KEY" ]] || red "WARNING: LLM_API_KEY is empty; the app will run in baseline-only mode."

perm="$(stat -c '%a' "$ENV_FILE" 2>/dev/null || stat -f '%Lp' "$ENV_FILE" 2>/dev/null || echo '')"
if [[ -n "$perm" && "$perm" != "600" && "$perm" != "400" ]]; then
  red "WARNING: $ENV_FILE has mode $perm; recommended: chmod 600 $ENV_FILE"
fi

# --- 2. port conflict check (read-only; never stops anything) ----------------
port_in_use() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -Hltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]${port}$" && return 0
  elif command -v netstat >/dev/null 2>&1; then
    netstat -ltn 2>/dev/null | awk '{print $4}' | grep -Eq "[:.]${port}$" && return 0
  elif command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1 && return 0
  fi
  # Fallback: try to connect.
  (exec 3<>"/dev/tcp/127.0.0.1/${port}") 2>/dev/null && { exec 3>&- 3<&- ; return 0; }
  return 1
}

owned_by_this_stack() {
  # True when our own frontend container already publishes this port (re-deploy case).
  docker port "$FRONTEND_CONTAINER" 80 2>/dev/null | grep -Eq "[:.]${APP_PORT}$"
}

info "Checking host port ${APP_PORT}"
if port_in_use "$APP_PORT"; then
  if owned_by_this_stack; then
    info "Port ${APP_PORT} is held by ${FRONTEND_CONTAINER} (previous deploy of this stack); redeploying in place."
  else
    red "Port ${APP_PORT} is already in use by another process or container."
    red "This script will NOT stop anything. Edit APP_PORT in ${ENV_FILE} to a free port and re-run."
    if command -v ss >/dev/null 2>&1; then ss -Hltnp 2>/dev/null | grep -E "[:.]${APP_PORT} " || true; fi
    docker ps --format '  {{.Names}}\t{{.Ports}}' 2>/dev/null | grep -E ":${APP_PORT}->" || true
    exit 1
  fi
fi

# --- 3. build + start ---------------------------------------------------------
compose() { docker compose -p "$PROJECT" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

info "Validating compose file"
compose config -q

info "Building and starting ${PROJECT} (only port ${APP_PORT} is published)"
# shellcheck disable=SC2086
compose up -d $BUILD_FLAG --remove-orphans

# --- 4. wait for health -------------------------------------------------------
wait_healthy() {
  local name="$1" deadline=$(( SECONDS + HEALTH_TIMEOUT )) status
  printf 'Waiting for %s to become healthy ' "$name"
  while (( SECONDS < deadline )); do
    status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$name" 2>/dev/null || echo missing)"
    case "$status" in
      healthy) echo " ok"; return 0 ;;
      exited|dead) echo; die "$name exited. Logs: docker compose -p $PROJECT -f $COMPOSE_FILE logs $name" ;;
    esac
    printf '.'; sleep 3
  done
  echo
  compose ps
  compose logs --tail 60 "$name" || true
  die "$name not healthy after ${HEALTH_TIMEOUT}s"
}
wait_healthy "$BACKEND_CONTAINER"
wait_healthy "$FRONTEND_CONTAINER"

# --- 5. end-to-end check through Nginx --------------------------------------
HEALTH_URL="http://127.0.0.1:${APP_PORT}/api/health"
info "GET ${HEALTH_URL}"
code="$(curl -sS -o /tmp/ftec5510_health.json -w '%{http_code}' --max-time 15 "$HEALTH_URL" || echo 000)"
if [[ "$code" != "200" ]]; then
  compose logs --tail 60 || true
  die "health check returned HTTP ${code} (expected 200)"
fi
cat /tmp/ftec5510_health.json; echo

green "Deployed. Open: http://<server-ip>:${APP_PORT}/"
green "Firewall (if ufw is enabled):  sudo ufw allow ${APP_PORT}/tcp"
echo "Logs:  docker compose -p $PROJECT -f $COMPOSE_FILE logs -f"
echo "Stop:  docker compose -p $PROJECT -f $COMPOSE_FILE down        # keeps the ftec5510_prod_pgdata volume"
