# Installs the OMNIPROOF skill for Claude Code (Windows PowerShell).
#   .\install.ps1                      -> personal:  ~/.claude/skills/omniproof
#   .\install.ps1 -Project C:\my\repo  -> project:   C:\my\repo\.claude\skills\omniproof
#   add -Force to replace an existing installation (it is never overwritten silently)
param([string]$Project = "", [switch]$Force)
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skill\omniproof"
if ($Project) { $base = Join-Path $Project ".claude\skills" } else { $base = Join-Path $HOME ".claude\skills" }
$dest = Join-Path $base "omniproof"
if (Test-Path $dest) {
    if (-not $Force) { Write-Host "$dest already exists. Re-run with -Force to replace it."; exit 1 }
    Remove-Item -Recurse -Force $dest
}
New-Item -ItemType Directory -Force $base | Out-Null
Copy-Item -Recurse $src $dest -Exclude "__pycache__"
Get-ChildItem -Recurse -Directory -Filter "__pycache__" $dest | Remove-Item -Recurse -Force
python (Join-Path $dest "scripts\omniproof.py") --version
Write-Host "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof."
