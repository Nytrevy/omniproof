#!/usr/bin/env bash
# Installs the OMNIPROOF skill for Claude Code (macOS/Linux/Git Bash).
#   ./install.sh                 -> personal: ~/.claude/skills/omniproof
#   ./install.sh /path/to/repo   -> project:  /path/to/repo/.claude/skills/omniproof
#   FORCE=1 ./install.sh         -> replace an existing installation (never overwritten silently)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$here/skill/omniproof"
[ -f "$src/SKILL.md" ] || { echo "error: $src/SKILL.md not found (run from the repository root)"; exit 1; }

py=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
    py="$c"; break
  fi
done
[ -n "$py" ] || { echo "error: Python 3.9 or newer is required (python3 or python on PATH)"; exit 1; }

if [ -n "${1:-}" ]; then
  [ -d "$1" ] || { echo "error: project folder $1 does not exist"; exit 1; }
  base="$1/.claude/skills"
else
  base="$HOME/.claude/skills"
fi
dest="$base/omniproof"
if [ -e "$dest" ] || [ -L "$dest" ]; then
  if [ "${FORCE:-0}" != "1" ]; then echo "$dest already exists. Re-run with FORCE=1 to replace it."; exit 1; fi
  rm -rf -- "$dest"
fi
mkdir -p "$base"
cp -R "$src" "$dest"
find "$dest" -name "__pycache__" -type d -prune -exec rm -rf {} +
"$py" "$dest/scripts/omniproof.py" --version
echo "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof."
echo
echo "One more step, so that Claude uses it without being told. Add this line to $([ -n "${1:-}" ] && echo "$1/CLAUDE.md" || echo "~/.claude/CLAUDE.md"):"
echo "  Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."
