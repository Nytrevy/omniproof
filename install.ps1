# Installs the OMNIPROOF skill (Windows PowerShell).
#   .\install.ps1                      personal: ~/.claude/skills/omniproof
#   .\install.ps1 -Project C:\my\repo  project:  C:\my\repo\.claude\skills\omniproof
#   -Target claude|agents|cursor|gemini   which agent (default claude; agents = Codex and others that read .agents/skills)
#   -SkillOnly                         only SKILL.md, without proof mode and its Python files
#   -Force                             replace an existing installation (it is never overwritten silently)
param([string]$Project = "", [switch]$Force, [string]$Target = "claude", [switch]$SkillOnly)
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skill\omniproof"
if (-not (Test-Path (Join-Path $src "SKILL.md"))) { Write-Host "error: $src\SKILL.md not found"; exit 1 }
if ($Project -and -not (Test-Path $Project -PathType Container)) { Write-Host "error: project folder $Project does not exist"; exit 1 }

# Where each agent looks for skills, and the file it reads at the start of a session. Gemini CLI and Antigravity both read .agents\skills.
$root = if ($Project) { $Project } else { $HOME }
switch ($Target) {
    "claude" { $dir = ".claude\skills"; $memo = if ($Project) { Join-Path $root "CLAUDE.md" } else { Join-Path $HOME ".claude\CLAUDE.md" } }
    "agents" { $dir = ".agents\skills"; $memo = if ($Project) { Join-Path $root "AGENTS.md" } else { (Join-Path $HOME ".codex\AGENTS.md") + " (Codex) or your agent's own file" } }
    "gemini" { $dir = ".agents\skills"; $memo = if ($Project) { Join-Path $root "GEMINI.md" } else { Join-Path $HOME ".gemini\GEMINI.md" } }
    "cursor" { $dir = ".cursor\skills"; $memo = if ($Project) { Join-Path $root "AGENTS.md" } else { "your user rules in Cursor's settings" } }
    default { Write-Host "error: unknown target '$Target': use claude, agents, cursor or gemini"; exit 1 }
}

# Python 3.9+: try python, then the py launcher. Only proof mode needs it.
$py = $null
foreach ($cand in @(@("python"), @("py", "-3"))) {
    if (Get-Command $cand[0] -ErrorAction SilentlyContinue) {
        $args2 = @($cand | Select-Object -Skip 1) + @("-c", "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)")
        try { $ErrorActionPreference = "Continue"; & $cand[0] @args2 2>$null | Out-Null; $ok = $LASTEXITCODE -eq 0 } catch { $ok = $false } finally { $ErrorActionPreference = "Stop" }
        if ($ok) { $py = $cand; break }
    }
}

$base = Join-Path $root $dir
$dest = Join-Path $base "omniproof"
if (Test-Path $dest) {
    if (-not $Force) { Write-Host "$dest already exists. Re-run with -Force to replace it."; exit 1 }
    Remove-Item -Recurse -Force $dest
}
New-Item -ItemType Directory -Force $base | Out-Null
if ($SkillOnly) {
    New-Item -ItemType Directory $dest | Out-Null
    Copy-Item (Join-Path $src "SKILL.md") $dest
} else {
    Copy-Item -Recurse $src $dest
    Get-ChildItem -Recurse -Directory -Filter "__pycache__" $dest | Remove-Item -Recurse -Force
    if ($py) {
        $runArgs = @($py | Select-Object -Skip 1) + @((Join-Path $dest "scripts\omniproof.py"), "--version")
        & $py[0] @runArgs
        if ($LASTEXITCODE -ne 0) { Write-Host "error: the installed skill did not start"; exit 1 }
    } else { Write-Host "warning: no Python 3.9 or newer on PATH (python or py). The skill works without it; only proof mode needs it." }
}
if ($Target -eq "claude") { Write-Host "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof." }
else { Write-Host "Installed to $dest. Start a new session in your agent to load it." }
Write-Host ""
Write-Host "One more step, so that the agent uses it without being told. Add this line to ${memo}:"
Write-Host "  Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."
exit 0
