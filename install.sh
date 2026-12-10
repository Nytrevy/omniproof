#!/usr/bin/env bash
# Installs the OMNIPROOF skill for Claude Code (macOS/Linux/Git Bash).
#   ./install.sh                 -> personal: ~/.claude/skills/omniproof
#   ./install.sh /path/to/repo   -> project:  /path/to/repo/.claude/skills/omniproof
#   FORCE=1 ./install.sh         -> replace an existing installation (never overwritten silently)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
base="${1:-$HOME}/.claude/skills"
[ -n "${1:-}" ] || base="$HOME/.claude/skills"
dest="$base/omniproof"
if [ -e "$dest" ]; then
  if [ "${FORCE:-0}" != "1" ]; then echo "$dest already exists. Re-run with FORCE=1 to replace it."; exit 1; fi
  rm -rf -- "$dest"
fi
mkdir -p "$base"
cp -R "$here/skill/omniproof" "$dest"
find "$dest" -name "__pycache__" -type d -prune -exec rm -rf {} +
python3 "$dest/scripts/omniproof.py" --version 2>/dev/null || python "$dest/scripts/omniproof.py" --version
echo "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof."
