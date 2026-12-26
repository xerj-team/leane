#!/usr/bin/env bash
# Deploy leane.xerj.org static site to Cloudflare Pages (aliases: lean-e.xerj.org, lean.xerj.org).
#
# Usage:
#   CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... bash deploy.sh [project-name]
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="${1:-xerj-lean-e}"
NODE_BIN="${NODE_BIN:-/home/make/ai/xerj-bench-data/node/current/bin}"
export PATH="$NODE_BIN:$PATH"

if [[ -z "${CLOUDFLARE_API_TOKEN:-}" ]]; then
  echo "Set CLOUDFLARE_API_TOKEN (and CLOUDFLARE_ACCOUNT_ID if multiple accounts) before deploying." >&2
  exit 1
fi

npx --yes wrangler pages deploy "$HERE" \
  --project-name "$PROJECT" \
  --branch main

if [[ -f "$HERE/../rflx/ops/check_leane_sync.py" ]]; then
  echo "Checking sibling rflx & xerj-hub-cloud sync with leane SDK..."
  python3 "$HERE/../rflx/ops/check_leane_sync.py" --strict-siblings
fi
