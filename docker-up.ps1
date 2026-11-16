[CmdletBinding()]
param(
    [switch]$Cpu
)
$ErrorActionPreference = "Stop"
Write-Host "Construyendo la imagen de CognitiveAgent..."
& docker compose -f compose.yaml build
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
$useGpu = $false
if (-not $Cpu) {
    Write-Host "Comprobando si CUDA esta disponible dentro de Docker..."
    & docker run --rm --gpus all --entrypoint python cognitive-agent-pizarra:tfm `
        -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 1)" `
        2>$null | Out-Null
    $useGpu = $LASTEXITCODE -eq 0
}
$composeArguments = @("compose", "-f", "compose.yaml")
if ($useGpu) {
    Write-Host "CUDA disponible: Whisper utilizara la GPU."
    $composeArguments += @("-f", "compose.gpu.yaml")
} else {
    Write-Host "CUDA no disponible: Whisper utilizara la CPU."
}
$composeArguments += "up"
& docker @composeArguments
exit $LASTEXITCODE
