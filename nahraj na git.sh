#!/bin/bash
# Nahraje Čistič na GitHub (krovak1/cistic). S parametrem "release" vytvoří i tag → GitHub Actions sestaví balíčky.
set -e
cd "$(dirname "$0")"
REPO="krovak1/cistic"
VER=$(python3 -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('cistic_app/config.py').read()).group(1))")
[ -d .git ] || { git init -b main; git config core.autocrlf input; }
if ! git remote get-url origin >/dev/null 2>&1; then
  if command -v gh >/dev/null && ! gh repo view "$REPO" >/dev/null 2>&1; then
    gh repo create "$REPO" --public --source . --remote origin
  else
    git remote add origin "https://github.com/$REPO.git"
  fi
fi
git add -A
MSG="Čistič $VER"; [ -n "${1:-}" ] && [ "$1" != "release" ] && MSG="$1"
git commit -m "$MSG" || echo "Žádné změny k uložení."
git push -u origin main
if [ "${1:-}" = "release" ] || [ "${2:-}" = "release" ]; then
  git tag -f "v$VER"
  git push -f origin "v$VER"
  echo "✔ Tag v$VER odeslán – GitHub Actions sestaví RPM, DEB a Arch/Manjaro balíček do Releases."
fi
echo "✔ Hotovo: https://github.com/$REPO"
