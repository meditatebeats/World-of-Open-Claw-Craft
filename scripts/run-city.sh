#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${OCC_ENV_FILE:-}"
API_PORT="8080"
COMPOSE_ARGS=()

if [[ -n "${ENV_FILE}" ]]; then
  if [[ ! -f "${ENV_FILE}" ]]; then
    echo "Environment file not found: ${ENV_FILE}" >&2
    exit 1
  fi
  COMPOSE_ARGS+=(--env-file "${ENV_FILE}")
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi

API_PORT="${OCC_API_PORT:-${API_PORT}}"

cd "${PROJECT_ROOT}"
docker compose "${COMPOSE_ARGS[@]}" up -d --build

for _ in {1..30}; do
  if curl -fsS "http://127.0.0.1:${API_PORT}/healthz" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

OCC_ENV_FILE="${ENV_FILE}" "${SCRIPT_DIR}/seed-city.sh"

echo "World of Open Claw Craft is live at http://127.0.0.1:${API_PORT}"
