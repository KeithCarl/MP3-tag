#!/usr/bin/env bash
# Update the app on the server to the latest merged version and restart it.
# Usage: ./deploy.sh
set -euo pipefail

SERVICES=(mp3tag-backend mp3tag-frontend)

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

# Wait up to 30 seconds for an address to answer.
wait_for() {
  local name=$1 url=$2
  for _ in {1..30}; do
    if curl -fs --max-time 2 -o /dev/null "$url"; then
      echo "    $name is running"
      return
    fi
    sleep 1
  done
  journalctl -u "mp3tag-$name" -n 30 --no-pager || true
  fail "The $name does not answer. Its latest log lines are above."
}

# Everything is in a function, so bash has read the whole script before git replaces it.
main() {
  cd "$(dirname "${BASH_SOURCE[0]}")"
  [[ $EUID -ne 0 ]] || fail "Run this without sudo. It asks for your password when needed."

  if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
    git status --short --untracked-files=no
    fail "The files above were changed on this server. Nothing was updated."
  fi

  echo "==> Getting the latest version from GitHub"
  git fetch origin main
  git switch --quiet main
  git merge --ff-only --quiet origin/main ||
    fail "This server has its own commits, so it can't be updated automatically."

  # Compare with the last successful deploy, not the last pull, so that a failed
  # install is tried again next time.
  local marker last
  marker=$(git rev-parse --git-path last-deployed)
  last=$(cat "$marker" 2>/dev/null || true)
  changed() {
    [[ -z $last ]] || ! git diff --quiet "$last" HEAD -- "$1" 2>/dev/null
  }

  if changed backend/requirements.txt; then
    echo "==> Installing backend packages"
    backend/.venv/bin/pip install --quiet -r backend/requirements.txt
  fi
  if changed frontend/package-lock.json; then
    echo "==> Installing frontend packages"
    (cd frontend && npm ci --no-audit --no-fund)
  fi

  echo "==> Restarting"
  sudo systemctl restart "${SERVICES[@]}"
  wait_for backend http://localhost:8000/health
  wait_for frontend http://localhost:5173

  git rev-parse HEAD >"$marker"
  echo "==> Done. Now running: $(git log -1 --format='%h %s (%cr)')"
  echo "    Reload the page in your browser with Ctrl+Shift+R."
}

main "$@"
exit
