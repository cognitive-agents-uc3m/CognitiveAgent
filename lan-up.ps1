[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9.:-]+$')][string]$LanHost,[switch]$Cpu)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    $lanConfig=Join-Path $PSScriptRoot '.env.lan'
    if (-not (Test-Path -LiteralPath $lanConfig)) {
        $passwordBytes=New-Object byte[] 18
        $generator=[Security.Cryptography.RandomNumberGenerator]::Create()
        $generator.GetBytes($passwordBytes);$generator.Dispose()
        $classroomPassword=[Convert]::ToBase64String($passwordBytes)
        $classroomHash=(& docker run --rm caddy:2.10-alpine caddy hash-password --plaintext $classroomPassword).Trim()
        if($LASTEXITCODE -ne 0){throw 'No se pudo generar la clave del aula.'}
        @("CLASSROOM_HOST=$LanHost",'CLASSROOM_USER=aula',"CLASSROOM_PASSWORD_HASH='$classroomHash'") | Set-Content -LiteralPath $lanConfig -Encoding ascii
        @('Usuario: aula',"Clave: $classroomPassword",'Mantener este archivo privado.') | Set-Content -LiteralPath 'deploy/acceso-aula.txt' -Encoding utf8
    } else {
        (Get-Content -LiteralPath $lanConfig) -replace '^CLASSROOM_HOST=.*$',"CLASSROOM_HOST=$LanHost" | Set-Content -LiteralPath $lanConfig -Encoding ascii
    }
    & docker image inspect cognitive-agent-pizarra:tfm 2>$null | Out-Null
    if($LASTEXITCODE -ne 0){
        & docker compose -f compose.yaml build profesor
        if($LASTEXITCODE -ne 0){throw 'No se pudo construir la imagen base.'}
    }
    $composeArgs=@('compose','--env-file','.env','--env-file','.env.lan','-f','compose.yaml')
    if(-not $Cpu){$composeArgs+=@('-f','compose.gpu.yaml')}
    $composeArgs+=@('-f','compose.lan.yaml')
    & docker @composeArgs build profesor
    if($LASTEXITCODE -ne 0){throw 'No se pudo actualizar la imagen del aula.'}
    & docker @composeArgs up -d --no-build profesor alumno aula-https
    if($LASTEXITCODE -ne 0){throw 'No se pudo desplegar el aula.'}
    $gateway=(& docker @composeArgs ps -q aula-https).Trim()
    $exported=$false
    for($attempt=0;$attempt -lt 15;$attempt++){
        & docker cp "${gateway}:/data/caddy/pki/authorities/local/root.crt" 'deploy/certificado-aula.crt' 2>$null
        if($LASTEXITCODE -eq 0){$exported=$true;break}
        Start-Sleep -Seconds 1
    }
    if(-not $exported){throw 'No se pudo exportar el certificado del aula.'}
    @("Profesor: https://${LanHost}:8543/profesor","Alumno: https://${LanHost}:8543/alumno",'',
      'Instalar certificado-aula.crt como autoridad raiz del usuario en los dos portatiles.',
      'Windows: certutil -user -addstore Root certificado-aula.crt',
      'Credenciales en acceso-aula.txt. Instrucciones en README.md.') |
      Set-Content -LiteralPath 'deploy/conexion-aula.txt' -Encoding utf8
    Write-Host "Profesor: https://${LanHost}:8543/profesor"
    Write-Host "Alumno: https://${LanHost}:8543/alumno"
    Write-Host 'Certificado y credenciales preparados en deploy/.'
} finally {Pop-Location}
