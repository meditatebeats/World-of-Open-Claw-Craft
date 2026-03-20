#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${OCC_ENV_FILE:-}"
COMPOSE_ARGS=()

if [[ -n "${ENV_FILE}" ]]; then
  if [[ ! -f "${ENV_FILE}" ]]; then
    echo "Environment file not found: ${ENV_FILE}" >&2
    exit 1
  fi
  COMPOSE_ARGS+=(--env-file "${ENV_FILE}")
fi

cd "${PROJECT_ROOT}"
docker compose "${COMPOSE_ARGS[@]}" exec -T city-api python -m app.seed
