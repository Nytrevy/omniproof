# Installs the OMNIPROOF skill for Claude Code (Windows PowerShell).
#   .\install.ps1                      -> personal:  ~/.claude/skills/omniproof
#   .\install.ps1 -Project C:\my\repo  -> project:   C:\my\repo\.claude\skills\omniproof
#   add -Force to replace an existing installation (it is never overwritten silently)
param([string]$Project = "", [switch]$Force)
$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "skill\omniproof"
if (-not (Test-Path (Join-Path $src "SKILL.md"))) { Write-Host "error: $src\SKILL.md not found"; exit 1 }

# Python 3.9+: try python, then the py launcher
$py = $null
foreach ($cand in @(@("python"), @("py", "-3"))) {
    $exe = Get-Command $cand[0] -ErrorAction SilentlyContinue
    if ($exe) {
        $args2 = @($cand | Select-Object -Skip 1) + @("-c", "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)")
        & $cand[0] @args2 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $cand; break }
    }
}
if (-not $py) { Write-Host "error: Python 3.9 or newer is required (python or py on PATH)"; exit 1 }

if ($Project) {
    if (-not (Test-Path $Project -PathType Container)) { Write-Host "error: project folder $Project does not exist"; exit 1 }
    $base = Join-Path $Project ".claude\skills"
} else { $base = Join-Path $HOME ".claude\skills" }
$dest = Join-Path $base "omniproof"
if (Test-Path $dest) {
    if (-not $Force) { Write-Host "$dest already exists. Re-run with -Force to replace it."; exit 1 }
    Remove-Item -Recurse -Force $dest
}
New-Item -ItemType Directory -Force $base | Out-Null
Copy-Item -Recurse $src $dest
Get-ChildItem -Recurse -Directory -Filter "__pycache__" $dest | Remove-Item -Recurse -Force
$runArgs = @($py | Select-Object -Skip 1) + @((Join-Path $dest "scripts\omniproof.py"), "--version")
& $py[0] @runArgs
if ($LASTEXITCODE -ne 0) { Write-Host "error: the installed skill did not start"; exit 1 }
Write-Host "Installed to $dest. In Claude Code, run /reload-skills (or start a new session); invoke with /omniproof."
$memo = if ($Project) { Join-Path $Project "CLAUDE.md" } else { Join-Path $HOME ".claude\CLAUDE.md" }
Write-Host ""
Write-Host "One more step, so that Claude uses it without being told. Add this line to ${memo}:"
Write-Host "  Before you write code for a request that adds or changes behaviour (feature, bug fix, validation), invoke the omniproof skill. Not for typos, renames, docs or questions."
