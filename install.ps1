# project-genome installer — Windows (PowerShell).
#
#   irm https://raw.githubusercontent.com/ishan-parihar/project-genome/main/install.ps1 | iex
#
# Installs the `genome` CLI as a Python package: uv -> pipx -> pip, the same
# chain as install.sh, with the PATH edit done in the Windows registry.
#
# The skill takes ONE real copy at the canonical root (~/.agents/skills, the only
# root a skills backup covers) and links every other detected root at it - the
# same shape `npx skills add -g` writes, so a machine that has used both paths
# holds one copy and N links rather than N copies. It also writes the
# project-genome entry into .skill-lock.json so `npx skills update` refreshes
# THIS copy instead of installing a second one beside it.
#
# Flags:
#   -Skill        also install the skill bundle into the detected harness dirs
#   -Dir <path>   extra skills root for -Skill (repeatable)
#   -CopySkill    copy the skill into every root instead of linking one canonical copy
#   -FromGitHub   install the CLI from the Git repo instead of PyPI
#   -NoCta        skip the star/donate epilogue (also: $env:SKIP_CTA = '1')
#   -Worktrunk    also install the worktrunk CLI via winget/cargo — optional, off by
#                 default ($env:SKIP_WORKTRUNK = '1' overrides the switch)
#   -ForceRoot    allow running as an elevated administrator

param(
    [switch]$Skill,
    [string[]]$Dir,
    [switch]$CopySkill,
    [switch]$FromGitHub,
    [switch]$Worktrunk,
    [switch]$NoCta,
    [switch]$ForceRoot
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

# The bundle is a separate explicit step. Check its prerequisite HERE, at request
# time: a git-less host that only learns this after the CLI rungs have run is a
# host holding a partial install and a confusing tail — the same defect that was
# fixed in install.sh. Refuse before anything is installed.
if ($Skill -and -not (Get-Command git -ErrorAction SilentlyContinue)) {
    Die "-Skill needs git to fetch the bundle — install git, install the CLI without -Skill, or run the CLI-only install and add the bundle later"
}

$Name = 'genome'
$Pkg = 'project-genome'
$Repo = 'https://github.com/ishan-parihar/project-genome.git'
$Branch = 'main'
$TargetName = 'project-genome'

function Info($msg) { Write-Host "==> $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "warn: $msg" -ForegroundColor Yellow }
function Die($msg) {
    Write-Host "error: $msg" -ForegroundColor Red
    Write-Host "      fix it, then re-run this installer."
    exit 1
}

# The last rung of the chain, and it must actually reach the floor: pip --user is
# REFUSED on an externally-managed Python (PEP 668, which Debian/Ubuntu/Mint mark
# on their system Pythons and which also appears inside some Windows-managed
# Pythons). An isolated venv is the one pip install that never touches a managed
# Python, so fall back to it. Returns $true when the venv install succeeded and
# leaves the venv's bin dir in $script:VenvBinDir for the verify step to check.
$script:VenvBinDir = ''
function New-IsolatedVenv($Pkg, $FromGitHub) {
    $dir = Join-Path $env:LOCALAPPDATA 'project-genome\tool'
    $script:VenvBinDir = Join-Path $dir 'Scripts'
    Info "pip --user was refused - creating an isolated venv at $dir"
    try {
        & $py.Source -m venv --clear $dir
        if ($LASTEXITCODE -ne 0) { Warn "could not create the venv at $dir"; return $false }
        $pip = Join-Path $script:VenvBinDir 'pip.exe'
        if ($FromGitHub) { & $pip install --quiet --force-reinstall "git+$Repo" }
        else              { & $pip install --quiet --force-reinstall $Pkg }
        if ($LASTEXITCODE -ne 0) { Warn "the venv pip install failed"; return $false }
        return $true
    } catch {
        Warn "the venv fallback failed: $($_.Exception.Message)"
        return $false
    }
}

# ── root guard ───────────────────────────────────────────────────────────────
# Root/Administrator-owned files break every later upgrade (the tool writes its
# registry and cards under the user profile), so refuse by default.
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin -and -not $ForceRoot) {
    Die "Don't run as Administrator — this installs into your user profile. Re-run in a normal shell (override: -ForceRoot)."
}

# ── architecture (the registry is the truth under Windows emulation) ────────
$Arch = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Environment').PROCESSOR_ARCHITECTURE
Info "platform: Windows/$Arch"

# ── prerequisites: a Python >= 3.11 interpreter ─────────────────────────────
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $py) {
    Die "python is not installed or not on PATH — project-genome needs Python >= 3.11 (stdlib only). Install it from python.org or the Microsoft Store, then re-run."
}
$pyVer = & $py.Source -c 'import sys; print("%d.%d" % sys.version_info[:2])'
$pyOk = & $py.Source -c 'import sys; print(1 if sys.version_info[:2] >= (3, 11) else 0)'
if ($pyOk -ne '1') {
    Die "python is $pyVer; project-genome needs >= 3.11 (it uses tomllib, added in 3.11). Upgrade Python, then re-run."
}
Info "python $pyVer ok"

# ── install: uv -> pipx -> pip ───────────────────────────────────────────────
$installedWith = ''
if ($FromGitHub) {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Die "-FromGitHub needs git — install git, or drop the flag to install from PyPI" }
    Info "installing from the Git repository (unreleased build)"
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv tool install --force --from "git+$Repo" $Pkg; $installedWith = 'uv (from git)'
    }
    elseif (Get-Command pipx -ErrorAction SilentlyContinue) {
        pipx install --force "git+$Repo"; $installedWith = 'pipx (from git)'
    }
    else {
        & $py.Source -m pip install --user --force-reinstall "git+$Repo"
        if ($LASTEXITCODE -eq 0) {
            $installedWith = 'pip --user (from git)'
        }
        elseif (New-IsolatedVenv $Pkg $true) {
            $installedWith = 'pip (isolated venv, from git - system Python is externally-managed)'
        }
    }
}
else {
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Info "installing with uv"
        uv tool install --force $Pkg 2>$null
        if ($LASTEXITCODE -eq 0) { $installedWith = 'uv' }
        else {
            Warn "uv tool install failed — trying pipx"
            if (-not (Get-Command pipx -ErrorAction SilentlyContinue)) {
                Die "uv could not install $Pkg and pipx is not installed. Install pipx (pipx install pipx) or uv (winget install --id=astral-sh.uv), then re-run."
            }
            pipx install --force $Pkg; $installedWith = 'pipx'
        }
    }
    elseif (Get-Command pipx -ErrorAction SilentlyContinue) {
        Info "installing with pipx"
        pipx install --force $Pkg; $installedWith = 'pipx'
    }
    else {
        Info "installing with pip"
        & $py.Source -m pip install --user --upgrade $Pkg
        if ($LASTEXITCODE -eq 0) {
            $installedWith = 'pip --user'
        }
        elseif (New-IsolatedVenv $Pkg $false) {
            $installedWith = 'pip (isolated venv - system Python is externally-managed)'
        }
    }
}
# The CLI is the point of the script, but the same pre-publication retry install.sh
# performs: every PyPI rung refusing on a host that HAS git means the package is not
# published yet, and the from-git install is one command away on this very machine.
# Telling the operator to re-run with a flag repeats the failure instead of fixing it.
if (-not $installedWith -and (Get-Command git -ErrorAction SilentlyContinue)) {
    Warn "the package is not on PyPI yet - retrying from the Git repository"
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv tool install --force --from "git+$Repo" $Pkg
        if ($LASTEXITCODE -eq 0) { $installedWith = 'uv (from git)' }
    }
    elseif (Get-Command pipx -ErrorAction SilentlyContinue) {
        pipx install --force "git+$Repo"
        if ($LASTEXITCODE -eq 0) { $installedWith = 'pipx (from git)' }
    }
    else {
        & $py.Source -m pip install --user --force-reinstall "git+$Repo"
        if ($LASTEXITCODE -eq 0) { $installedWith = 'pip --user (from git)' }
        elseif (New-IsolatedVenv $Pkg $true) { $installedWith = 'pip (isolated venv, from git)' }
    }
}
if (-not $installedWith) { Die "the install did not report a successful method — see the errors above (the package may not be published yet: try -FromGitHub)" }
Info "installed via $installedWith"

# ── PATH (user scope; merge, never overwrite) ───────────────────────────────
# uv and pipx land in %USERPROFILE%\.local\bin on Windows. The PATH edit goes
# to the USER environment variable in the registry, so it survives new shells.
$binDir = Join-Path $env:USERPROFILE '.local\bin'
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not $userPath) { $userPath = '' }
if (($userPath -split ';') -notcontains $binDir) {
    [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $binDir), 'User')
    Info "PATH updated for new shells (user scope): $binDir"
}
$env:Path = "$binDir;$env:Path"

# ── verify ──────────────────────────────────────────────────────────────────
# Check the binary THIS run installed, the same rule the bash installer follows:
# on a machine that already had a genome somewhere on PATH, verifying that one
# reports success for a stale build while the copy just installed sits unchecked.
# The venv rung's bin dir is not on PATH yet, so look there first.
$genomeCmd = $null
if ($script:VenvBinDir -and (Test-Path (Join-Path $script:VenvBinDir "$Name.exe"))) {
    $genomeCmd = Get-Item (Join-Path $script:VenvBinDir "$Name.exe")
}
if (-not $genomeCmd) { $genomeCmd = Get-Command $Name -ErrorAction SilentlyContinue }
if (-not $genomeCmd -and (Test-Path (Join-Path $binDir "$Name.exe"))) {
    $genomeCmd = Get-Item (Join-Path $binDir "$Name.exe")
}
if (-not $genomeCmd) { Die "$Name is not on PATH — open a new shell and re-run, or add $binDir to your PATH" }
$versionOut = & $genomeCmd.Source --version 2>&1
if ($versionOut -notmatch '^genome ') { Die "the installed CLI did not run: $versionOut" }
Info "verified: $versionOut ($($genomeCmd.Source))"

# ── registry: record this install in the machine manifest ──────────────────
# The same reason install.sh does it: the registry is what stops an upgrade from
# leaving stragglers behind, and a pip/uv/pipx install is exactly the kind of copy
# that otherwise goes untracked. `genome installs scan` finds what this misses.
reg_install() {
    param($Kind, $Path, $Note)
    try {
        & $genomeCmd.Source installs register $Kind $Path --note $Note *>$null
        if ($LASTEXITCODE -eq 0) { Info "registered: $Path" } else { Warn "could not register $Path — `genome installs scan` will find it" }
    } catch {
        Warn "could not register $Path — `genome installs scan` will find it"
    }
}
if ($genomeCmd) { reg_install 'bin' $genomeCmd.Source 'via install.ps1' }

# ── worktrunk: the parallel-agent worktree CLI (optional, off by default) ───
# `wt` (worktrunk) gives each parallel agent an isolated git worktree; the agents
# module coordinates across them. A package-managed binary, so this step delegates
# to a package manager and never fetches an arbitrary script — the installer
# bootstraps, the manager owns updates. Off by default for the same reason -Skill is.
function Install-Worktrunk {
    # On Windows winget installs the binary as `git-wt`: `wt` is Windows Terminal's own
    # command, so worktrunk avoids the alias conflict by shipping under the other name.
    foreach ($name in 'wt', 'git-wt') {
        if (Get-Command $name -ErrorAction SilentlyContinue) {
            Info "worktrunk already present: $( (& $name --version 2>$null | Select-Object -First 1) )"
            return
        }
    }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $cmd = 'winget install --id max-sixty.worktrunk --accept-source-agreements --accept-package-agreements'
    } elseif (Get-Command cargo -ErrorAction SilentlyContinue) {
        $cmd = 'cargo install worktrunk --locked'
    } else {
        Warn "no winget or cargo found — install worktrunk with: winget install max-sixty.worktrunk"
        return
    }
    Info "installing worktrunk: $cmd"
    cmd /c "$cmd" 2>&1 | Out-Null
    $have = @('wt', 'git-wt') | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue }
    if ($have) {
        Info "worktrunk installed as $have"
    } else {
        Warn "could not install worktrunk automatically — run this yourself: $cmd"
    }
}
if ($Worktrunk -and -not $env:SKIP_WORKTRUNK) { Install-Worktrunk }

# ── skill bundle (optional) ─────────────────────────────────────────────────
# The canonical skills root: ONE real copy lives there, because it is the root a
# skills backup covers. Every other detected root gets a link at that copy — the
# shape `npx skills add -g` writes — so a machine that has used both installers
# converges on one copy instead of accumulating a clone per harness. The relative
# link target is computed per root depth: a fixed '..\.agents\skills' resolves
# into the wrong tree for any root that is not one level deep.
$script:SkillCanonRoot = Join-Path $env:USERPROFILE '.agents\skills'
# The lock file, MEASURED 2026-10-30: it sits at ~/.agents/.skill-lock.json — one
# level ABOVE the skills root — and that is the copy the skills-backup service
# stages. Writing it inside skills/ puts the entry where no CLI ever looks.
$script:SkillLock = Join-Path $env:USERPROFILE '.agents\.skill-lock.json'
function GetRelativePath {
    param([string]$From, [string]$To)
    $f = (Resolve-Path $From).Path; $t = (Resolve-Path $To).Path
    $fi = $f.TrimEnd('\\').Split('\\'); $ti = $t.TrimEnd('\\').Split('\\')
    $n = 0; while ($n -lt $fi.Count -and $n -lt $ti.Count -and $fi[$n] -ceq $ti[$n]) { $n++ }
    $up = @(); for ($i = $n; $i -lt $fi.Count; $i++) { $up += '..' }
    return (($up + $ti[$n..($ti.Count - 1)]) -join '\\')
}
function skills_lock_entry {
    param([string]$CanonDest)
    if (-not $genomeCmd) { return }
    $lock = $script:SkillLock
    $obj = [ordered]@{ version = 3; skills = [ordered]@{} }
    if (Test-Path $lock) {
        try {
            $existing = Get-Content $lock -Raw | ConvertFrom-Json
            if ($existing.version) { $obj.version = $existing.version }
            foreach ($p in $existing.skills.PSObject.Properties) {
                $obj.skills[$p.Name] = [ordered]@{
                    gitRepo = $p.Value.gitRepo; gitBranch = $p.Value.gitBranch
                    version = $p.Value.version; installedAt = $p.Value.installedAt
                    skillFolderHash = $p.Value.skillFolderHash
                    skillPath = $p.Value.skillPath; source = $p.Value.source
                }
            }
        } catch { Warn "could not read $lock — it will be rewritten with only this skill" }
    }
    $hash = (Get-ChildItem $CanonDest -Recurse -File | Where-Object { $_.FullName -notlike '*\.git\*' } |
        Sort-Object FullName | ForEach-Object { $_.FullName.Substring($CanonDest.Length + 1) + ' ' + (Get-FileHash $_.FullName).Hash } |
        Out-String)
    $b = [System.Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($hash))
    $obj.skills['project-genome'] = [ordered]@{
        gitRepo = $Repo; gitBranch = $Branch; version = '2026.10-1'
        installedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        skillFolderHash = ([BitConverter]::ToString($b).Replace('-','')) -replace '^(.{8}).{8}(.{4})$', '$1....$2'
        skillPath = 'SKILL.md'; source = 'ishan-parihar/project-genome'
    }
    try {
        ($obj | ConvertTo-Json -Depth 6) | Set-Content $lock -Encoding UTF8
        Info "skill-lock: project-genome added"
    } catch { Warn "could not write $lock — `npx skills add` may install a second copy" }
    if ($genomeCmd) { reg_install 'skill-lock' $lock 'via install.ps1 -Skill' }
}
if ($Skill) {
    $roots = @()
    # Every harness root that exists, plus the canonical one always. The list is
    # wider than the three this installer used to probe: .zcode, .codegpt and
    # opencode also hold real skills, and a link at an as-yet-uncreated root is
    # harmless.
    foreach ($d in @($script:SkillCanonRoot,
                     (Join-Path $env:USERPROFILE '.claude\skills'),
                     (Join-Path $env:USERPROFILE '.zcode\skills'),
                     (Join-Path $env:USERPROFILE '.codex\skills'),
                     (Join-Path $env:USERPROFILE '.codegpt\skills'),
                     (Join-Path $env:APPDATA 'opencode\skills'))) {
        if ((Test-Path $d) -or ($d -eq $script:SkillCanonRoot)) { $roots += $d }
    }
    foreach ($extra in $Dir) { if ($extra) { $roots += $extra } }
    if ($roots.Count -eq 0) {
        $roots = @($script:SkillCanonRoot)
        Info "no harness skills directory found — using $($roots[0])"
    }
    $canonDest = Join-Path $script:SkillCanonRoot $TargetName
    New-Item -ItemType Directory -Force -Path $script:SkillCanonRoot | Out-Null

    # A LINK AT THE CANONICAL DESTINATION IS A DELIBERATE UNIFICATION, NOT A BROKEN
    # INSTALL. It points at the repository this machine develops, and that repository is
    # the source of truth - so a link is reported and left alone.
    #
    # This branch MUST come before the `.git` test below, because Test-Path FOLLOWS the
    # link: with a linked canonical root the old ordering could not tell a link from a
    # clone, so the fetch/reset --hard ran against the DEVELOPER'S OWN WORKING TREE - the
    # one place uncommitted work lives. install.sh had the same defect and was fixed on
    # 2026-11-21; this is the Windows twin of that fix.
    $canonIsLink = $false
    if (Test-Path $canonDest) { $canonIsLink = (New-Object System.IO.FileInfo($canonDest)).LinkType -ne $null }
    if ($canonIsLink) {
        $canonTarget = (New-Object System.IO.FileInfo($canonDest)).Target
        if ($canonTarget) { $canonTarget = $canonTarget[0] }
        Info "skill: $canonDest -> $canonTarget - a link, left alone"
        Info "  update it by updating that repository: git -C $canonTarget pull"
    }
    elseif (Test-Path (Join-Path $canonDest '.git')) {
        # ANY uncommitted file blocks the reset, not only scripts/genome. The old guard
        # tested scripts/genome alone and then reset UNCONDITIONALLY on the next line -
        # so it printed "not resetting it" while doing exactly that, and a clone holding
        # uncommitted src/, SKILL.md or references/ was wiped with the one file it
        # checked clean. Same defect class as install.sh, fixed the same day.
        $dirty = & git -C $canonDest status --porcelain 2>$null
        if ($dirty) {
            Warn "$canonDest has uncommitted changes - not resetting it"
            Warn "  inspect it with: git -C $canonDest status --porcelain"
            Warn "  upgrade that copy with: genome installs upgrade --apply (from inside $canonDest)"
        }
        else {
            git -C $canonDest fetch origin $Branch --quiet; git -C $canonDest reset --hard "origin/$Branch" --quiet
            if ($LASTEXITCODE -eq 0) { Info "updated skill: $canonDest" } else { Warn "could not update $canonDest" }
        }
    }
    else {
        if (Test-Path $canonDest) { Remove-Item $canonDest -Recurse -Force }
        git clone --depth 1 --branch $Branch $Repo $canonDest --quiet 2>$null
        if ($LASTEXITCODE -eq 0) { Info "installed skill: $canonDest" } else { Warn "could not clone the skill into $canonDest" }
    }
    if ($genomeCmd) { reg_install 'skill' $canonDest 'via install.ps1 -Skill' }

    foreach ($root in $roots) {
        if ($root -eq $script:SkillCanonRoot) { continue }
        $dest = Join-Path $root $TargetName
        if ($CopySkill) {
            # The escape hatch for a harness that does not follow symlinks.
            New-Item -ItemType Directory -Force -Path $root | Out-Null
            if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
            if (Copy-Item $canonDest $dest -Recurse) { Info "copied skill: $dest" }
            else { Warn "could not copy the skill into $dest" }
            continue
        }
        $want = GetRelativePath -From $root -To $canonDest
        if (Test-Path $dest) {
            $isLink = (New-Object System.IO.FileInfo($dest)).LinkType -ne $null
            if ($isLink) {
                $cur = (New-Object System.IO.FileInfo($dest)).Target
                if ($cur) { $cur = $cur[0] }
                if ($cur -eq $want) { Info "skill already linked: $dest"; continue }
                Remove-Item $dest -Force
            }
            else {
                # A real copy from an earlier installer run. Verified identical
                # before it is replaced, so a root holding local work never loses
                # it silently — the same check install.sh makes.
                $same = $true
                $a = Get-ChildItem $canonDest -Recurse -File | Where-Object { $_.FullName -notlike '*\.git\*' } | ForEach-Object { $_.FullName.Substring($canonDest.Length + 1) } | Sort-Object
                $b = Get-ChildItem $dest -Recurse -File | Where-Object { $_.FullName -notlike '*\.git\*' } | ForEach-Object { $_.FullName.Substring($dest.Length + 1) } | Sort-Object
                if ($null -ne (Compare-Object $a $b)) { $same = $false }
                if ($same) {
                    foreach ($rel in $b) {
                        if ((Get-FileHash (Join-Path $canonDest $rel)).Hash -ne (Get-FileHash (Join-Path $dest $rel)).Hash) { $same = $false; break }
                    }
                }
                if ($same) {
                    Remove-Item $dest -Recurse -Force
                    Info "replaced identical skill copy with a link: $dest"
                }
                else {
                    Warn "$dest differs from the canonical copy — keeping it (compare: diff -rq $canonDest $dest)"
                    if ($genomeCmd) { reg_install 'skill' $dest 'via install.ps1 -Skill (kept: differs from canonical)' }
                    continue
                }
            }
        }
        try {
            New-Item -ItemType SymbolicLink -Path $dest -Target $want -Force | Out-Null
            Info "linked skill: $dest -> $want"
            if ($genomeCmd) { reg_install 'skill' $root 'via install.ps1 -Skill (root links the canonical copy)' }
        }
        catch { Warn "could not link the skill into $root (a symlink needs Developer Mode or an elevated shell)" }
    }
    skills_lock_entry $canonDest
}


# ── summary ─────────────────────────────────────────────────────────────────
Write-Host ''
Write-Host 'project-genome installed.'
Write-Host ''
Write-Host '  genome init --profile software   # scaffold a knowledge genome'
Write-Host '  genome wake                      # orient a fresh agent'
Write-Host '  genome lint                      # check the roles and their mutability'
Write-Host ''
# The same gap install.sh had: an installed user asks how to get the next version,
# and a uv/pipx tool cannot be upgraded by the CLI (`genome upgrade` only covers a
# vendored copy). The installer is the update mechanism, so it must say so.
Write-Host 'To update later, re-run this installer (it is idempotent):'
Write-Host '  irm https://raw.githubusercontent.com/ishan-parihar/project-genome/main/install.ps1 | iex'
Write-Host 'On Linux/macOS:  curl -fsSL https://raw.githubusercontent.com/ishan-parihar/project-genome/main/install.sh | bash'
Write-Host ''
Write-Host 'A repo that VENDORS scripts/genome updates that copy with: genome installs upgrade --apply'
Write-Host ''
if ($Skill) {
    Write-Host 'The skill bundle is installed too — agents pick up the methodology and references.'
}
else {
    Write-Host 'The CLI is installed. For the agent methodology + references, add -Skill'
    Write-Host '(or: npx skills add ishan-parihar/project-genome --agent ''*'' --skill ''*'' -y).'
}
Write-Host ''

# ── CTA ─────────────────────────────────────────────────────────────────────
if (-not $NoCta -and $env:SKIP_CTA -ne '1') {
    Write-Host '──────────────────────────────────────────────────────'
    Write-Host ' ⭐  Found project-genome useful? Star it:  https://github.com/ishan-parihar/project-genome'
    Write-Host ' 💜  Want to support development?'
    Write-Host '     GitHub Sponsors : https://github.com/sponsors/ishan-parihar'
    Write-Host '     Razorpay (UPI)  : https://rzp.io/rzp/ishan-parihar'
    Write-Host '──────────────────────────────────────────────────────'
}
