[CmdletBinding()]
param([switch]$Cpu)
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    & docker image inspect cognitive-agent-pizarra:tfm 2>$null | Out-Null
    if($LASTEXITCODE -ne 0){
        & docker compose -f compose.yaml build profesor
        if($LASTEXITCODE -ne 0){throw "No se pudo construir la imagen base de pizarra."}
    }
    if(-not (Test-Path -LiteralPath '.env.lan')){
        $localArgs=@{LanHost='localhost'}
        if($Cpu){$localArgs.Cpu=$true}
        & .\lan-up.ps1 @localArgs
    }
    $composeArgs=@('compose','--env-file','.env','--env-file','.env.lan','-f','compose.yaml')
    if(-not $Cpu){$composeArgs+=@('-f','compose.gpu.yaml')}
    $composeArgs+=@('-f','compose.lan.yaml','-f','compose.tunnel.yaml')
    & docker @composeArgs build profesor
    if($LASTEXITCODE -ne 0){throw 'No se pudo actualizar la imagen del aula.'}
    & docker @composeArgs up -d --no-build profesor alumno aula-tunnel-gateway aula-tunnel
    if($LASTEXITCODE -ne 0){throw 'No se pudo iniciar el acceso sin certificados.'}
    $logSince=$null
    $recentTunnelLogs=(& docker @composeArgs logs --no-color --tail 30 aula-tunnel 2>&1 | Out-String)
    if($recentTunnelLogs -match 'Unauthorized: Tunnel not found'){
        Write-Host 'El proveedor ha invalidado el tunel anterior. Creando un enlace nuevo...'
        $logSince=[DateTime]::UtcNow.ToString('o')
        & docker @composeArgs restart aula-tunnel
        if($LASTEXITCODE -ne 0){throw 'No se pudo renovar el tunel.'}
        Start-Sleep -Seconds 3
    }
    $publicAddress=$null
    for($attempt=0;$attempt -lt 40;$attempt++){
        $logArgs=@('logs','--no-color','--tail','100')
        if($logSince){$logArgs+=@('--since',$logSince)}
        $logArgs+='aula-tunnel'
        $tunnelLogs=(& docker @composeArgs @logArgs 2>&1 | Out-String)
        $urls=[regex]::Matches($tunnelLogs,'https://[a-z0-9-]+\.trycloudflare\.com')
        if($urls.Count -gt 0 -and $tunnelLogs -match 'Registered tunnel connection'){$publicAddress=$urls[$urls.Count-1].Value;break}
        Start-Sleep -Seconds 2
    }
    if(-not $publicAddress){throw 'El proveedor aún no ha creado el enlace. Revisa los logs de aula-tunnel.'}
    @("Profesor: $publicAddress/profesor","Alumno: $publicAddress/alumno","Revision: $publicAddress/revision",'Panel en este portatil: http://localhost:7870/control','',
      'No hay que instalar certificados. Accede con las credenciales de acceso-aula.txt.',
      'Camara USB y microfono conectados a este portatil. Mantener abierto /control.',
      'Necesita Internet y este ordenador encendido con Docker abierto.',
      'El enlace es temporal: si se reinicia el túnel, vuelve a ejecutar tunnel-up.ps1 para obtener el actual.') |
      Set-Content -LiteralPath 'deploy/conexion-sin-certificado.txt' -Encoding utf8
    Write-Host "Profesor: $publicAddress/profesor"
    Write-Host "Alumno: $publicAddress/alumno"
    Write-Host "Revision: $publicAddress/revision"
    Write-Host 'Mismo usuario y contraseña de deploy/acceso-aula.txt. No instalar certificados.'
} finally {Pop-Location}
