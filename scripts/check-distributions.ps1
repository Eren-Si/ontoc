param(
    [Parameter(Mandatory)] [string] $Dist,
    [Parameter(Mandatory)] [string] $PythonVersion,
    [Parameter(Mandatory)] [string] $Scratch
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true

$repo = Split-Path -Parent $PSScriptRoot
$distPath = (Resolve-Path -LiteralPath $Dist).Path
$scratchPath = (New-Item -ItemType Directory -Path $Scratch).FullName
$runtime = Join-Path $scratchPath "runtime.txt"
$dists = @(
    (Get-ChildItem -LiteralPath $distPath -Filter '*.whl').FullName
    (Get-ChildItem -LiteralPath $distPath -Filter '*.tar.gz').FullName
)

Push-Location $repo
try {
    uv run --no-project --python $PythonVersion python -I scripts/verify_distributions.py $distPath
    uv export --locked --no-dev --no-emit-project --output-file $runtime --quiet
}
finally {
    Pop-Location
}
Push-Location $scratchPath
try {
    foreach ($package in $dists) {
        $kind = if ($package.EndsWith('.whl')) { 'wheel' } else { 'sdist' }
        $venv = Join-Path $scratchPath $kind
        uv venv --python $PythonVersion $venv
        $python = Join-Path $venv $(if ($IsWindows) { 'Scripts/python.exe' } else { 'bin/python' })
        uv pip sync --python $python --require-hashes $runtime
        uv pip install --python $python --no-deps $package
        uv pip check --python $python
        & $python -I (Join-Path $repo 'tests/wheel_smoke.py') (Join-Path $scratchPath "$kind.sha256")
    }
    $wheelDigest = (Get-Content -Raw wheel.sha256).Trim()
    $sdistDigest = (Get-Content -Raw sdist.sha256).Trim()
    if ($wheelDigest -cne $sdistDigest -or $wheelDigest -cnotmatch '^[0-9a-f]{64}$') {
        throw 'Wheel and sdist produce different manifests.'
    }
    Set-Content -Encoding ascii -Path manifest.sha256 -Value $wheelDigest
}
finally {
    Pop-Location
}
