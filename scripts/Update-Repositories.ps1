param(
    [string[]]$RepositoryPaths = @(),
    [switch]$FetchOnly
)

$ErrorActionPreference = "Stop"
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$publicSources = @(
    @{
        Name = "main-repo"
        Url = "https://github.com/fiirbandwith/main-repo.git"
        Branch = "main"
    },
    @{
        Name = "live-music-translation"
        Url = "https://github.com/fiirbandwith/live-music-translation.git"
        Branch = "main"
    }
)

$candidatePaths = @(
    $repositoryRoot,
    (Join-Path $repositoryRoot "live-music-translation"),
    (Join-Path $repositoryRoot "machine-vision"),
    (Join-Path $repositoryRoot "webapp\beach-please-ops")
)

foreach ($path in $RepositoryPaths) {
    if ([System.IO.Path]::IsPathRooted($path)) {
        $candidatePaths += $path
    } else {
        $candidatePaths += (Join-Path $repositoryRoot $path)
    }
}

$repositories = New-Object 'System.Collections.Generic.List[string]'
$seenRoots = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

foreach ($candidate in $candidatePaths) {
    if (-not (Test-Path -LiteralPath $candidate -PathType Container)) {
        continue
    }

    $resolvedPath = (Resolve-Path -LiteralPath $candidate).Path
    if (-not (Test-Path -LiteralPath (Join-Path $resolvedPath ".git"))) {
        continue
    }

    $topLevel = & git -C $resolvedPath rev-parse --show-toplevel
    if ($LASTEXITCODE -ne 0) {
        throw "Nu s-a putut identifica repository-ul Git: $resolvedPath"
    }

    $topLevel = (Resolve-Path -LiteralPath $topLevel.Trim()).Path
    if ($seenRoots.Add($topLevel)) {
        $repositories.Add($topLevel)
    }
}

if ($repositories.Count -eq 0) {
    throw "Nu a fost găsit niciun repository Git în căile configurate."
}

$rootRepository = $repositories[0]
foreach ($source in $publicSources) {
    $refspec = "+refs/heads/*:refs/remotes/$($source.Name)/*"
    Write-Host "`n[$($source.Name)] Fetch de la $($source.Url)..."
    & git -C $rootRepository fetch --prune $source.Url $refspec
    if ($LASTEXITCODE -ne 0) {
        throw "Fetch eșuat pentru sursa publică '$($source.Name)'."
    }
}

foreach ($repo in $repositories) {
    if ($FetchOnly) {
        Write-Host "[$repo] Fetch terminat; actualizarea working tree-ului a fost omisă (-FetchOnly)."
        continue
    }

    $branch = & git -C $repo branch --show-current
    if ($LASTEXITCODE -ne 0) {
        throw "Nu s-a putut citi branch-ul curent pentru: $repo"
    }
    if (-not $branch) {
        Write-Warning "[$repo] Repository în detached HEAD; am făcut doar fetch."
        continue
    }

    if ([string]::Equals($repo, $rootRepository, [System.StringComparison]::OrdinalIgnoreCase)) {
        if ($branch -ne "main") {
            Write-Host "[$repo] Branch-ul '$branch' a fost păstrat; actualizarea automată se aplică doar pe 'main'."
            continue
        }
        $target = "refs/remotes/main-repo/$($publicSources[0].Branch)"
    } else {
        & git -C $repo fetch --all --prune
        if ($LASTEXITCODE -ne 0) {
            throw "Fetch eșuat pentru repository-ul: $repo"
        }

        $target = & git -C $repo rev-parse --abbrev-ref --symbolic-full-name '@{upstream}' 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $target) {
            Write-Warning "[$repo] Branch-ul '$branch' nu are upstream; am făcut doar fetch."
            continue
        }
        $target = $target.Trim()
    }

    $changes = & git -C $repo status --porcelain
    if ($LASTEXITCODE -ne 0) {
        throw "Nu s-a putut verifica working tree-ul pentru: $repo"
    }
    if ($changes) {
        Write-Warning "Working tree-ul nu este curat; am omis pull-ul pentru a proteja modificările locale."
        continue
    }

    $counts = & git -C $repo rev-list --left-right --count "HEAD...$target"
    if ($LASTEXITCODE -ne 0) {
        throw "Nu s-a putut compara branch-ul cu ținta '$target' din: $repo"
    }
    $aheadBehind = ($counts -split '\s+') | Where-Object { $_ -ne "" }
    $ahead = [int]$aheadBehind[0]
    $behind = [int]$aheadBehind[1]

    if ($ahead -gt 0 -and $behind -gt 0) {
        Write-Warning "[$repo] Branch-ul '$branch' și '$target' au divergit; am omis update-ul."
        continue
    }
    if ($behind -eq 0) {
        Write-Host "[$repo] Branch-ul '$branch' este la zi cu '$target' (ahead: $ahead)."
        continue
    }

    Write-Host "[$repo] Fast-forward '$branch' din '$target'..."
    & git -C $repo merge --ff-only $target
    if ($LASTEXITCODE -ne 0) {
        throw "Fast-forward eșuat pentru repository-ul: $repo"
    }
}
