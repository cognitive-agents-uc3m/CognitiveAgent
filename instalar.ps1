[CmdletBinding()]
param([switch]$Cpu,[switch]$SinGoogle)
# Instala todo lo necesario para ejecutar Cognitive Agent Pizarra sin Docker en Windows 10/11.
# Se puede ejecutar varias veces: lo que ya esta instalado se salta.
#   powershell -ExecutionPolicy Bypass -File "...\CognitiveAgentPizarra\instalar.ps1"
# -Cpu        no instala las librerias de la tarjeta grafica NVIDIA.
# -SinGoogle  no abre el inicio de sesion de Google Cloud.
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'   # Invoke-WebRequest es mucho mas rapido sin barra
$raiz=$PSScriptRoot
$ENTORNO='cognitive-pizarra'
$MODELO_OLLAMA='qwen3:4b-instruct-2507-q4_K_M'
$pasos=9; $paso=0
function Paso($texto){ $script:paso++; Write-Host ""; Write-Host "[$script:paso/$pasos] $texto" -ForegroundColor Cyan }
function Ok($texto){ Write-Host "    OK  $texto" -ForegroundColor Green }
function Aviso($texto){ Write-Host "    !!  $texto" -ForegroundColor Yellow }
function Ejecutar([string]$exe,[string[]]$argumentos){
    & $exe @argumentos
    if($LASTEXITCODE -ne 0){ throw "Fallo: $exe $($argumentos -join ' ') (codigo $LASTEXITCODE)" }
}
function Winget([string]$id,[string]$nombre){
    if(-not (Get-Command winget -ErrorAction SilentlyContinue)){
        throw "No se encuentra winget (Instalador de aplicaciones de Microsoft Store). Instala $nombre a mano y vuelve a ejecutar este script."
    }
    # winget devuelve un codigo distinto de 0 cuando el programa ya esta instalado
    # (0x8A150061) o no hay version nueva (0x8A15002B): eso cuenta como exito.
    $yaInstalado=@(0,-1978335135,-1978335189)
    Write-Host "    Instalando $nombre con winget (puede tardar unos minutos; las barras de progreso son normales)..."
    & winget install -e --id $id --scope user --silent --disable-interactivity --accept-package-agreements --accept-source-agreements
    if($yaInstalado -notcontains $LASTEXITCODE){
        Write-Host "    Reintentando sin --scope user (algunos programas solo se instalan para todos los usuarios)..."
        & winget install -e --id $id --silent --disable-interactivity --accept-package-agreements --accept-source-agreements
        if($yaInstalado -notcontains $LASTEXITCODE){ throw "No se pudo instalar $nombre con winget (codigo $LASTEXITCODE). Instalalo a mano y vuelve a ejecutar este script." }
    }
    Write-Host "    $nombre instalado."
}
function RutasRegistradas([string]$patron){
    # Donde dice Windows que esta instalado un programa (Panel de control > Programas).
    $claves='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
            'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
            'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
    foreach($p in Get-ItemProperty $claves -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like $patron }){
        if($p.InstallLocation){ $p.InstallLocation.Trim('"').TrimEnd('\') }
        if($p.UninstallString){ Split-Path -Parent ($p.UninstallString -replace '^"([^"]+)".*$','$1' -replace '\.exe\s.*$','.exe') }
    }
}
function BuscarConda {
    $candidatos=@("$env:USERPROFILE\miniconda3","$env:USERPROFILE\anaconda3","$env:LOCALAPPDATA\miniconda3",
                  "$env:LOCALAPPDATA\anaconda3","$env:LOCALAPPDATA\Programs\miniconda3","$env:ProgramData\miniconda3",
                  "$env:ProgramData\anaconda3","C:\miniconda3","C:\anaconda3") +
                @(RutasRegistradas 'Miniconda*') + @(RutasRegistradas 'Anaconda*')
    foreach($base in $candidatos){
        if($base -and (Test-Path -LiteralPath "$base\Scripts\conda.exe")){ return $base }
    }
    $c=Get-Command conda.exe -ErrorAction SilentlyContinue
    if($c){ return (Split-Path -Parent (Split-Path -Parent $c.Source)) }
    return $null
}
function BuscarOllama {
    foreach($p in @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe","$env:ProgramFiles\Ollama\ollama.exe") +
                  @(RutasRegistradas 'Ollama*' | ForEach-Object { "$_\ollama.exe" })){
        if($p -and (Test-Path -LiteralPath $p)){ return $p }
    }
    $c=Get-Command ollama.exe -ErrorAction SilentlyContinue
    if($c){ return $c.Source }
    return $null
}
function LeerEnv {
    $valores=@{}
    if(Test-Path -LiteralPath "$raiz\.env"){
        foreach($linea in Get-Content -LiteralPath "$raiz\.env" -Encoding UTF8){
            if($linea -match '^\s*([^#=\s][^=]*?)\s*=\s*(.*?)\s*$'){ $valores[$matches[1]]=$matches[2].Trim('"',"'") }
        }
    }
    return $valores
}
function EsEjemplo($valor){ return (-not $valor) -or ($valor -match '^(TU_|SU_|<)') }

Write-Host "Instalador de Cognitive Agent Pizarra" -ForegroundColor White
Write-Host "Carpeta: $raiz"

# 1. Python (Miniconda) ------------------------------------------------------------
Paso "Python (Miniconda)"
$conda=BuscarConda
if(-not $conda){
    Winget 'Anaconda.Miniconda3' 'Miniconda'
    $conda=BuscarConda
    if(-not $conda){ throw "Miniconda se ha instalado pero no se encuentra conda.exe. Cierra esta ventana, abre otra y vuelve a ejecutar el instalador." }
}
Ok "conda en $conda"

# 2. Entorno de Python con sus paquetes ---------------------------------------------
Paso "Entorno '$ENTORNO' y paquetes de Python"
$envDir="$conda\envs\$ENTORNO"; $py="$envDir\python.exe"
if(-not (Test-Path -LiteralPath $py)){
    # Solo conda-forge: evita tener que aceptar los terminos de los canales de Anaconda.
    Ejecutar "$conda\Scripts\conda.exe" @('create','-y','-n',$ENTORNO,'--override-channels','-c','conda-forge','python=3.12')
}
Ejecutar $py @('-m','pip','install','--upgrade','pip','--disable-pip-version-check','-q')
Ejecutar $py @('-m','pip','install','--disable-pip-version-check','-r',"$raiz\requirements.txt",
               'mediapipe==0.10.35','websockets==15.0.1','httpx==0.28.1','huggingface_hub','truststore')
Ok "paquetes instalados en $envDir"

# 3. Tarjeta grafica NVIDIA (opcional) ----------------------------------------------
Paso "Aceleracion con tarjeta grafica NVIDIA"
$nvidia=Get-Command nvidia-smi -ErrorAction SilentlyContinue
if($Cpu){ Aviso "Omitido (-Cpu). Arranca la aplicacion con -Cpu." }
elseif(-not $nvidia){ Aviso "No hay tarjeta NVIDIA: arranca la aplicacion con -Cpu (la transcripcion sera algo mas lenta)." }
else{
    Ejecutar $py @('-m','pip','install','--disable-pip-version-check','-q',
                   'nvidia-cublas-cu12==12.9.2.10','nvidia-cudnn-cu12==9.27.0.42','nvidia-cuda-nvrtc-cu12==12.9.86')
    Ok "librerias CUDA instaladas para $((& nvidia-smi --query-gpu=name --format=csv,noheader) | Select-Object -First 1)"
}

# 4. Modelos de gestos y de voz -----------------------------------------------------
Paso "Modelos de gestos (MediaPipe) y de voz (Whisper)"
$gestos="$raiz\.data\gesture-models"; New-Item -ItemType Directory -Force $gestos | Out-Null
foreach($m in @(
    @{f='pose_landmarker_lite.task';u='https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task'},
    @{f='hand_landmarker.task';u='https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task'})){
    if(-not (Test-Path -LiteralPath "$gestos\$($m.f)")){ Invoke-WebRequest -UseBasicParsing $m.u -OutFile "$gestos\$($m.f)" }
}
Ok "modelos de gestos en .data\gesture-models"
$env:HF_HOME="$raiz\.data\hf-cache"; $env:HF_HUB_DISABLE_SYMLINKS_WARNING='1'
# truststore: usa los certificados de Windows (antivirus o proxies que inspeccionan HTTPS).
& $py -c "import truststore; truststore.inject_into_ssl(); from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small')"
if($LASTEXITCODE -eq 0){ Ok "Whisper small descargado en .data\hf-cache" }
else{ Aviso "No se pudo descargar Whisper ahora; la aplicacion lo descargara en el primer arranque." }

# 5. Enlace publico para el alumno (cloudflared) ------------------------------------
Paso "cloudflared (enlace publico del alumno)"
$cf="$raiz\tools\cloudflared.exe"
if(-not (Test-Path -LiteralPath $cf)){
    New-Item -ItemType Directory -Force "$raiz\tools" | Out-Null
    Invoke-WebRequest -UseBasicParsing 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe' -OutFile $cf
}
$firma=Get-AuthenticodeSignature -LiteralPath $cf
if($firma.Status -ne 'Valid' -or $firma.SignerCertificate.Subject -notmatch 'Cloudflare'){
    Remove-Item -LiteralPath $cf -Force
    throw "tools\cloudflared.exe no tiene una firma valida de Cloudflare; se ha borrado. Vuelve a ejecutar el instalador."
}
Ok "tools\cloudflared.exe firmado por Cloudflare"

# 6. Ollama (apuntes formateados) ---------------------------------------------------
Paso "Ollama y su modelo (para los apuntes formateados)"
$ollama=BuscarOllama
if(-not $ollama){ Winget 'Ollama.Ollama' 'Ollama'; $ollama=BuscarOllama }
if(-not $ollama){ throw "Ollama se ha instalado pero no se encuentra ollama.exe. Cierra esta ventana, abre otra y vuelve a ejecutar el instalador." }
Ok "Ollama en $ollama"
if(-not (Get-Process ollama -ErrorAction SilentlyContinue)){ Start-Process -WindowStyle Hidden $ollama -ArgumentList serve; Start-Sleep -Seconds 4 }
Ejecutar $ollama @('pull',$MODELO_OLLAMA)
Ok "modelo $MODELO_OLLAMA disponible"

# 7. Archivo .env (claves privadas) --------------------------------------------------
Paso "Configuracion privada (.env)"
if(-not (Test-Path -LiteralPath "$raiz\.env")){
    Copy-Item -LiteralPath "$raiz\.env.example" "$raiz\.env"
    Aviso "Se ha creado .env a partir del ejemplo."
}
$valores=LeerEnv
$faltan=@('GCP_PROJECT_ID','JEV_API_KEY') | Where-Object { EsEjemplo $valores[$_] }
if($faltan){
    Aviso "Faltan en .env: $($faltan -join ', '). Pide los valores a la persona responsable del proyecto."
    Aviso "Se abre el Bloc de notas: rellenalos y guarda el archivo (Ctrl+G)."
    Start-Process notepad.exe -ArgumentList "`"$raiz\.env`""
    Read-Host "    Pulsa Intro aqui cuando hayas guardado .env" | Out-Null
    $valores=LeerEnv
    $faltan=@('GCP_PROJECT_ID','JEV_API_KEY') | Where-Object { EsEjemplo $valores[$_] }
}
if($faltan){ Aviso "Siguen faltando: $($faltan -join ', '). La aplicacion no generara aclaraciones hasta completarlos." }
else{ Ok ".env completo (no se muestran los valores)" }

# 8. Google Cloud (Gemini) -----------------------------------------------------------
Paso "Google Cloud (acceso a Gemini)"
function BuscarGcloud {
    $c=Get-Command gcloud.cmd -ErrorAction SilentlyContinue; if($c){ return $c.Source }
    $bases=@("$env:LOCALAPPDATA\Google\Cloud SDK","${env:ProgramFiles(x86)}\Google\Cloud SDK",
             "$env:ProgramFiles\Google\Cloud SDK") + @(RutasRegistradas 'Google Cloud*')
    foreach($b in $bases){
        foreach($p in @("$b\google-cloud-sdk\bin\gcloud.cmd","$b\bin\gcloud.cmd")){
            if($b -and (Test-Path -LiteralPath $p)){ return $p }
        }
    }
    return $null
}
$adc="$env:APPDATA\gcloud\application_default_credentials.json"
if($SinGoogle){ Aviso "Omitido (-SinGoogle)." }
elseif(Test-Path -LiteralPath $adc){ Ok "ya hay credenciales de Google en este usuario de Windows" }
else{
    $gcloud=BuscarGcloud
    if(-not $gcloud){ Winget 'Google.CloudSDK' 'Google Cloud CLI'; $gcloud=BuscarGcloud }
    if(-not $gcloud){ throw "Google Cloud CLI se ha instalado pero no se encuentra gcloud. Cierra esta ventana, abre otra y vuelve a ejecutar el instalador." }
    Aviso "Se abrira el navegador: inicia sesion con la cuenta de Google autorizada en el proyecto."
    Ejecutar $gcloud @('auth','application-default','login')
    if(-not (EsEjemplo $valores['GCP_PROJECT_ID'])){
        Ejecutar $gcloud @('auth','application-default','set-quota-project',$valores['GCP_PROJECT_ID'])
    }
    Ok "credenciales de Google guardadas"
}

# 9. Comprobacion final --------------------------------------------------------------
Paso "Comprobacion final"
Push-Location $raiz
try{
    Ejecutar $py @('-c',"import sys; sys.path.insert(0,'src'); import fastapi, gradio, faster_whisper, mediapipe, fitz, google.genai; import cognitive_agent.adapters.inbound.http.app, cognitive_agent.adapters.inbound.gradio.student_app; print('    OK  la aplicacion se importa correctamente')")
} finally { Pop-Location }

Write-Host ""
Write-Host "Instalacion terminada." -ForegroundColor Green
$modo=$(if($Cpu -or -not $nvidia){' -Cpu'}else{''})
Write-Host "Para arrancar la aplicacion:"
Write-Host "    powershell -ExecutionPolicy Bypass -File `"$raiz\local-up.ps1`" -Tunel$modo" -ForegroundColor White
