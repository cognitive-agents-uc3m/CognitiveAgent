[CmdletBinding()]
param([switch]$Cpu,[switch]$Tunel)
# Arranque nativo, sin Docker: conda env cognitive-pizarra, Ollama local.
# Profesor y revision en http://localhost:7870, alumno en http://localhost:7871.
# -Tunel publica SOLO al alumno en un enlace https://...trycloudflare.com (cambia en cada arranque).
$ErrorActionPreference='Stop'
$registradas=Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
    Where-Object {$_.DisplayName -like 'Miniconda*' -or $_.DisplayName -like 'Anaconda*'} |
    ForEach-Object {if($_.InstallLocation){$_.InstallLocation.Trim('"').TrimEnd('\')}}
$envDir=@("$env:USERPROFILE\anaconda3","$env:USERPROFILE\miniconda3","$env:LOCALAPPDATA\miniconda3",
          "$env:LOCALAPPDATA\anaconda3","$env:LOCALAPPDATA\Programs\miniconda3","$env:ProgramData\miniconda3",
          "$env:ProgramData\anaconda3","C:\miniconda3","C:\anaconda3") + @($registradas) |
    ForEach-Object {"$_\envs\cognitive-pizarra"} |
    Where-Object {Test-Path -LiteralPath "$_\python.exe"} | Select-Object -First 1
if(-not $envDir){throw "No existe el entorno conda cognitive-pizarra. Ejecuta primero instalar.ps1 (solo hace falta una vez)."}
$py="$envDir\python.exe"
Push-Location $PSScriptRoot
try {
    if(Test-Path -LiteralPath .env){
        foreach($line in Get-Content -LiteralPath .env -Encoding UTF8){
            if($line -match '^\s*([^#=\s][^=]*?)\s*=\s*(.*?)\s*$'){Set-Item "Env:$($matches[1])" $matches[2].Trim('"',"'")}
        }
    }
    $pem="$env:USERPROFILE\anaconda3\envs\rayban-server\ssl-norton\cacert-with-norton.pem"
    if(Test-Path -LiteralPath $pem){$env:SSL_CERT_FILE=$pem;$env:REQUESTS_CA_BUNDLE=$pem}
    $nv="$envDir\Lib\site-packages\nvidia"
    $env:PATH="$nv\cublas\bin;$nv\cudnn\bin;$env:PATH"
    $env:PYTHONUTF8='1'
    $env:COGNITIVE_AGENT__STT__WHISPER_DEVICE=$(if($Cpu){'cpu'}else{'cuda'})
    $env:COGNITIVE_AGENT_GESTURES_SRC="$PSScriptRoot\modulo_gestos\src"
    $env:COGNITIVE_AGENT_GESTURE_MODELS="$PSScriptRoot\.data\gesture-models"
    $env:COGNITIVE_AGENT_STUDENT_BASE_URL='http://127.0.0.1:7871'
    $env:HF_HOME="$PSScriptRoot\.data\hf-cache"
    if(-not $env:GOOGLE_APPLICATION_CREDENTIALS){
        $adc="$env:APPDATA\gcloud\application_default_credentials.json"
        if(Test-Path -LiteralPath $adc){$env:GOOGLE_APPLICATION_CREDENTIALS=$adc}
    }
    $ollama="$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    if(-not (Get-Process ollama -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $ollama)){
        Start-Process -WindowStyle Hidden $ollama -ArgumentList serve
    }
    $ocupados=@(Get-NetTCPConnection -State Listen -LocalPort 7870,7871,7872,7873 -ErrorAction SilentlyContinue)
    if($ocupados){
        $pids=($ocupados.OwningProcess | Sort-Object -Unique) -join ', '
        throw "La aplicacion ya esta abierta (puertos 7870-7873 en uso, procesos $pids). Cierra la otra ventana de local-up.ps1 o ejecuta: Stop-Process -Id $pids"
    }
    New-Item -ItemType Directory -Force .data\logs | Out-Null
    $env:PORT='7870'
    $profesor=Start-Process -PassThru -NoNewWindow $py -ArgumentList 'gui.py' `
        -RedirectStandardOutput .data\logs\profesor.out.log -RedirectStandardError .data\logs\profesor.log
    Remove-Item Env:PORT
    Write-Host "Profesor:   http://localhost:7870/profesor"
    Write-Host "Proyeccion: http://localhost:7870/proyeccion"
    Write-Host "Alertas:    http://localhost:7870/alertas"
    Write-Host "Revision:   http://localhost:7870/revision"
    Write-Host "Inicia una clase en el profesor; el alumno arrancara solo en http://localhost:7871"
    $tuneles=@()
    # Pasarelas: servidores minimos que solo dejan pasar su pagina. Los tuneles nunca
    # apuntan a 7870, donde estan /profesor, /revision y toda la API.
    $pasarelas=@()
    function IniciarPasarela($p){
        $p.Proc=Start-Process -PassThru -NoNewWindow $py `
            -ArgumentList $p.Script,'--port',"$($p.Puerto)",'--target','http://127.0.0.1:7870' `
            -RedirectStandardOutput ".data\logs\$($p.Nombre).out.log" -RedirectStandardError ".data\logs\$($p.Nombre).log"
    }
    if($Tunel){
        $cf="$PSScriptRoot\tools\cloudflared.exe"
        if(-not (Test-Path -LiteralPath $cf)){throw "Falta tools\cloudflared.exe."}
        $pasarelas=@(
            @{Nombre='alertas';    Script='alertas_local.py';    Puerto=7872},
            @{Nombre='proyeccion'; Script='proyeccion_local.py'; Puerto=7873}
        )
        foreach($p in $pasarelas){ IniciarPasarela $p }
        $fecha=Get-Date -Format 'yyyy-MM-dd HH:mm'
        $tuneles=@(
            @{Nombre='alumno'; Puerto=7871; Ruta=''; Log="$PSScriptRoot\.data\logs\tunel.log"; Archivo='deploy\enlace-alumno.txt'; Color='Green'
              Titulo='ENLACE PARA EL ALUMNO'; Nota='funciona cuando haya una clase iniciada'
              Texto=@('No tiene contraseña: compartirlo solo con los alumnos de la clase.')},
            @{Nombre='proyeccion'; Puerto=7873; Ruta='/proyeccion'; Log="$PSScriptRoot\.data\logs\tunel-proyeccion.log"; Archivo='deploy\enlace-proyeccion.txt'; Color='Yellow'
              Titulo='ENLACE DE PROYECCION (para el ordenador del proyector)'; Nota='permite pasar diapositivas y señalar: no lo compartas con los alumnos'
              Texto=@('Muestra la diapositiva y el puntero; desde ella se pasan diapositivas y se señala.','No tiene contraseña: no lo compartas con los alumnos.')},
            @{Nombre='alertas'; Puerto=7872; Ruta='/alertas'; Log="$PSScriptRoot\.data\logs\tunel-alertas.log"; Archivo='deploy\enlace-alertas.txt'; Color='Cyan'
              Titulo='ENLACE DE ALERTAS (solo para el profesor)'; Nota='no lo compartas con los alumnos'
              Texto=@('Solo muestra las alertas de la clase.','No tiene contraseña: no lo compartas con los alumnos.')}
        )
        foreach($t in $tuneles){
            Remove-Item -LiteralPath $t.Log -ErrorAction SilentlyContinue
            $t.Proc=Start-Process -PassThru -WindowStyle Hidden $cf `
                -ArgumentList 'tunnel','--no-autoupdate','--logfile',$t.Log,'--url',"http://127.0.0.1:$($t.Puerto)"
            $t.Enlace=$null
        }
        for($i=0;$i -lt 60;$i++){
            $pendientes=@($tuneles | Where-Object {-not $_.Enlace -and -not $_.Proc.HasExited})
            if(-not $pendientes){break}
            Start-Sleep -Seconds 1
            foreach($t in $pendientes){
                if(Test-Path -LiteralPath $t.Log){
                    $texto=Get-Content -LiteralPath $t.Log -Raw
                    if($texto -match 'Registered tunnel connection'){
                        $t.Enlace=([regex]::Match($texto,'https://[a-z0-9-]+\.trycloudflare\.com')).Value
                    }
                }
            }
        }
        New-Item -ItemType Directory -Force deploy | Out-Null
        Write-Host ""
        foreach($t in $tuneles){
            if($t.Enlace){
                $url="$($t.Enlace)$($t.Ruta)"
                @("$($t.Titulo): $url","Generado: $fecha",'El enlace cambia cada vez que se arranca local-up.ps1 -Tunel.') + $t.Texto |
                    Set-Content -LiteralPath $t.Archivo -Encoding utf8
                Write-Host "$($t.Titulo): $url" -ForegroundColor $t.Color
                Write-Host "(guardado en $($t.Archivo); $($t.Nota))"
            } else { Write-Warning "No se pudo crear el enlace de $($t.Nombre). Revisa $($t.Log)" }
        }
        Write-Host ""
    }
    Write-Host "Logs en .data\logs. Ctrl+C para detener."
    $alumno=$null
    while(-not $profesor.HasExited){
        if(-not $alumno -or $alumno.HasExited){
            $alumno=Start-Process -PassThru -NoNewWindow $py `
                -ArgumentList 'student_local.py','--port','7871','--follow-latest' `
                -RedirectStandardOutput .data\logs\alumno.out.log -RedirectStandardError .data\logs\alumno.log
        }
        foreach($p in $pasarelas){ if($p.Proc.HasExited){ IniciarPasarela $p } }
        foreach($t in $tuneles){
            if($t.Proc -and $t.Proc.HasExited){
                Write-Warning "El tunel de $($t.Nombre) se ha cerrado; su enlace ya no funciona. Reinicia con -Tunel."
                $t.Proc=$null
            }
        }
        Start-Sleep -Seconds 5
    }
    throw "El profesor se ha detenido. Revisa .data\logs\profesor.log"
} finally {
    $procesos=@($tuneles | ForEach-Object {$_.Proc}) + @($pasarelas | ForEach-Object {$_.Proc}) + @($alumno,$profesor)
    foreach($p in $procesos){if($p -and -not $p.HasExited){Stop-Process -Id $p.Id -Force}}
    Pop-Location
}
