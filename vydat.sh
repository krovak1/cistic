#!/bin/bash
# Čistič – vydání jedním příkazem:
#   otestuje → připojí složku ke GitHubu → nahraje kód → pošle tag → spustí sestavení DEB, RPM, Arch/Manjaro a Windows
# Použití:  ./vydat.sh            (kód + tag vX.Y.Z z cistic_app/config.py)
#           ./vydat.sh "zpráva"   (vlastní text commitu)
set -u
cd "$(dirname "$0")"
REPO="${CISTIC_REPO:-krovak1/cistic}"
URL="${CISTIC_URL:-https://github.com/$REPO.git}"

say() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()  { printf '\033[1;32m✔ %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31m✘ %s\033[0m\n' "$*" >&2; exit 1; }

command -v git >/dev/null     || die "Chybí git (sudo apt install git / sudo dnf install git / sudo pacman -S git)"
command -v python3 >/dev/null || die "Chybí python3"
VER=$(python3 -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('cistic_app/config.py').read()).group(1))") \
  || die "Nelze přečíst verzi z cistic_app/config.py"
MSG="${1:-Čistič $VER}"

say "1/6  Testy"
for t in tests/test_*.py; do
  python3 "$t" >/dev/null 2>&1 || { python3 "$t"; die "Test $t selhal – nic se nenahrává."; }
done
ok "Všechny testy prošly"

say "2/6  Git repozitář a přihlášení"
[ -d .git ] || git init -q -b main
git config core.autocrlf input
git config user.name  >/dev/null || git config user.name  "Marek Chromý"
git config user.email >/dev/null || git config user.email "marekchromy@seznam.cz"
if git remote get-url origin >/dev/null 2>&1; then git remote set-url origin "$URL"; else git remote add origin "$URL"; fi
HAVE_GH=0; [ -z "${CISTIC_NO_GH:-}" ] && command -v gh >/dev/null && HAVE_GH=1
if [ "$HAVE_GH" = 1 ]; then
  if ! gh auth status >/dev/null 2>&1; then
    echo "Nejsi přihlášený na GitHub – spouštím přihlášení (gh)."
    gh auth login -p https -w || echo "(přihlášení přes gh se nepovedlo – zkusím push přes uložené přihlášení gitu)"
  fi
  gh auth setup-git >/dev/null 2>&1 || true
else
  echo "(gh se nepoužívá – git si případně řekne o uživatele a token)"
fi
ok "Remote: $URL"

say "3/6  Synchronizace s GitHubem"
if git ls-remote --exit-code --heads origin main >/dev/null 2>&1; then
  git fetch -q origin main || die "Nelze stáhnout z GitHubu (přihlášení / síť?)."
  # Navázat na historii z GitHubu a zachovat všechny lokální soubory tak, jak jsou.
  git update-ref refs/heads/main FETCH_HEAD
  git symbolic-ref HEAD refs/heads/main
  ok "Navázáno na origin/main ($(git rev-parse --short FETCH_HEAD))"
else
  git symbolic-ref HEAD refs/heads/main
  ok "Repozitář na GitHubu je prázdný nebo neexistuje – vytvářím první commit"
  if [ "$HAVE_GH" = 1 ] && ! gh repo view "$REPO" >/dev/null 2>&1; then
    gh repo create "$REPO" --public --source . --remote origin >/dev/null 2>&1 || true
  fi
fi
git add -A
git commit -q -m "$MSG" && ok "Commit: $MSG" || echo "Žádné nové změny k uložení."

say "4/6  Nahrávám kód"
if ! git push -u origin main; then
  echo "Push selhal, zkouším navázat na novější verzi z GitHubu…"
  git fetch -q origin main && git rebase origin/main && git push -u origin main \
    || die "Nahrání se nepovedlo. Zkontroluj přihlášení (gh auth login) a oprávnění k $REPO."
fi
ok "Kód je na GitHubu"

say "5/6  Tag v$VER → spustí sestavení balíčků"
git tag -f "v$VER" >/dev/null
OUT=$(git push -f origin "v$VER" 2>&1) || { echo "$OUT"; die "Tag se nepodařilo odeslat."; }
echo "$OUT"
if echo "$OUT" | grep -q "up-to-date" && [ "$HAVE_GH" = 1 ]; then
  echo "Tag už na GitHubu byl – spouštím sestavení ručně."
  gh workflow run release.yml -R "$REPO" --ref main || true
elif echo "$OUT" | grep -q "up-to-date"; then
  echo "Tag už na GitHubu byl a nic se nezměnilo. Sestavení spustíš ručně: GitHub → Actions → Release → Run workflow."
fi
ok "Tag v$VER odeslán"

say "6/6  Sestavení"
echo "Průběh:  https://github.com/$REPO/actions"
echo "Balíčky: https://github.com/$REPO/releases/tag/v$VER   (objeví se za pár minut)"
if [ "$HAVE_GH" = 1 ]; then
  sleep 6
  RID=$(gh run list -R "$REPO" -L 1 --json databaseId -q '.[0].databaseId' 2>/dev/null || true)
  if [ -n "${RID:-}" ]; then
    echo "Sleduji běh $RID (Ctrl+C = jen přestat sledovat, sestavení pokračuje)…"
    if gh run watch "$RID" -R "$REPO" --exit-status; then
      ok "Hotovo. Soubory v release:"
      gh release view "v$VER" -R "$REPO" --json assets -q '.assets[].name' 2>/dev/null || true
    else
      die "Sestavení selhalo – podívej se na log: gh run view $RID -R $REPO --log-failed"
    fi
  fi
fi
