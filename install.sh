#!/usr/bin/env bash
# Installs the OMNIPROOF skill (macOS/Linux/Git Bash).
#   ./install.sh                     personal: ~/.claude/skills/omniproof
#   ./install.sh /path/to/repo       project:  /path/to/repo/.claude/skills/omniproof
#   --target claude|agents|cursor|gemini   which agent (default claude; agents = Codex and others that read .agents/skills)
#   --skill-only                     only SKILL.md, without proof mode and its Python files
#   FORCE=1 ./install.sh ...         replace an existing installation (never overwritten silently)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$here/skill/omniproof"
[ -f "$src/SKILL.md" ] || { echo "error: $src/SKILL.md not found (run from the repository root)"; exit 1; }

project=""; target="claude"; skill_only=0
while [ $# -gt 0 ]; do
  case "$1" in
    --skill-only) skill_only=1 ;;
    --target) [ $# -ge 2 ] || { echo "error: --target needs a value: claude, agents, cursor or gemini"; exit 1; }; target="$2"; shift ;;
    --target=*) target="${1#--target=}" ;;
    -h|--help) sed -n '2,7s/^# \{0,1\}//p' "$0"; exit 0 ;;
    -*) echo "error: unknown option $1 (see --help)"; exit 1 ;;
    "") ;;
    *) [ -z "$project" ] || { echo "error: more than one project folder: $project and $1"; exit 1; }; project="$1" ;;
  esac
  shift
done
if [ -n "$project" ]; then [ -d "$project" ] || { echo "error: project folder $project does not exist"; exit 1; }; fi

# Where each agent looks for skills, and the file it reads at the start of a session. Gemini CLI and Antigravity both read .agents/skills.
root="${project:-$HOME}"
case "$target" in
  claude) dir=".claude/skills"; memo="$root/CLAUDE.md"; [ -n "$project" ] || memo="$HOME/.claude/CLAUDE.md" ;;
  agents) dir=".agents/skills"; memo="$root/AGENTS.md"; [ -n "$project" ] || memo="$HOME/.codex/AGENTS.md (Codex) or your agent's own file" ;;
  gemini) dir=".agents/skills"; memo="$root/GEMINI.md"; [ -n "$project" ] || memo="$HOME/.gemini/GEMINI.md" ;;
  cursor) dir=".cursor/skills"; memo="$root/AGENTS.md"; [ -n "$project" ] || memo="your user rules in Cursor's settings" ;;
  *) echo "error: unknown target '$target': use claude, agents, cursor or gemini"; exit 1 ;;
esac

py=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    py="$c"; break
  fi
done

base="$root/$dir"
dest="$base/omniproof"
if [ -e "$dest" ] || [ -L "$dest" ]; then
  if [ "${FORCE:-0}" != "1" ]; then echo "$dest already exists. Re-run with FORCE=1 to replace it."; exit 1; fi
  rm -rf -- "$dest"
fi
mkdir -p "$base"
if [ "$skill_only" = 1 ]; then
  mkdir "$dest"
  cp "$src/SKILL.md" "$dest/SKILL.md"
else
  cp -R "$src" "$dest"
  find "$dest" -name "__pycache__" -type d -prune -exec rm -rf {} +
  if [ -n "$py" ]; then "$py" "$dest/scripts/omniproof.py" --version
  else echo "warning: no Python 3.9 or newer on PATH (python3 or python). The skill works without it; only proof mode needs it."; fi
fi
if [ "$target" = claude ]; then echo "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof."
else echo "Installed to $dest. Start a new session in your agent to load it."; fi
echo
echo "One more step, so that the agent uses it without being told. Add this line to $memo:"
echo "  Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."
