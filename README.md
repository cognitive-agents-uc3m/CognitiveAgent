# Cognitive Agent Pizarra
Copia independiente de CognitiveAgent integrada con el m?dulo de pizarra de Markel.
## Flujo
1. El profesor inicia una clase. Puede utilizar una pizarra f?sica sin cargar PDF o subir una presentaci?n.
2. El detector actual identifica la expresi?n de?ctica, con el mismo filtro JEV configurado en el proyecto original.
3. El servidor solicita una foto nueva a la pagina del profesor, que tiene la camara. Revision mantiene el microfono.
4. El m?dulo rectifica la pizarra si se han marcado sus cuatro esquinas. Si dispone del punto se?alado, a?ade la marca y una ampliaci?n. Sin calibraci?n se utiliza el encuadre completo.
5. Gemini recibe las im?genes y la frase del profesor y devuelve una aclaraci?n breve.
6. La aclaraci?n se entrega al profesor y a la interfaz original del alumno. Revisi?n muestra la foto original, las im?genes enviadas, el prompt y el resultado.
Hay dos modos, elegidos para cada aclaracion. Si se sube un PDF, se generan las descripciones HTML de sus diapositivas y la aclaracion sale de la descripcion y del elemento senalado, sin usar la camara. Si no hay PDF, o la descripcion de esa diapositiva aun no esta lista, se usa la foto de la camara. En el modo foto, una c?mara apagada o una captura fallida producen un aviso; no se sustituye la foto por una respuesta de texto sin evidencia visual.
## Arranque
Con Docker Desktop abierto, desde PowerShell en esta carpeta:
```powershell
.\tunnel-up.ps1
```
Para equipos sin GPU NVIDIA:
```powershell
.\tunnel-up.ps1 -Cpu
```
El script construye las im?genes y muestra los enlaces HTTPS del profesor, alumno y revisi?n. Los enlaces temporales se guardan en `deploy/conexion-sin-certificado.txt`. No hay que instalar certificados. Las credenciales est?n en `deploy/acceso-aula.txt`.
En este port?til, Revisi?n tambi?n est? en `http://localhost:7870/revision`; el profesor, en `http://localhost:7870/profesor`.
Activa la camara en la pagina del profesor, en el portatil que la tiene conectada, y manten esa pestana visible: el gesto se analiza en su navegador. Abre Revision para permitir y elegir el microfono.
Para mejorar la lectura de la pizarra, calibra sus cuatro esquinas en la c?mara del profesor, en orden superior izquierda, superior derecha, inferior derecha e inferior izquierda. El gesto es una estimaci?n; Gemini recibe ese punto como aproximado. Si no hay un punto v?lido, utiliza la foto completa.
La interfaz del alumno y `student_local.py` se conservan id?nticos a la copia original. Siguen disponibles los atajos F7, F8, F9 y F2.
## Separaci?n del proyecto original
Docker utiliza el proyecto `cognitive-agent-pizarra`, im?genes `cognitive-agent-pizarra:*`, vol?menes propios y puertos externos 7870, 7871 y 8543. No reemplaza los contenedores ni las bases de datos del proyecto original. Los modelos y credenciales se configuran del mismo modo; Gemini y JEV siguen usando sus servicios externos.
El repositorio contiene una copia completa del agente, el m?dulo adjunto en `modulo_pizarra` y una copia del m?dulo de gestos en `modulo_gestos`. No necesita importar c?digo desde la carpeta original.
Los archivos `.env`, las credenciales y los datos locales quedan excluidos de Git. La copia conserva los archivos locales del proyecto original, pero Docker crea un volumen de datos nuevo para esta variante.
Las fotograf?as de revisi?n se guardan en `.data/snapshot-review` al ejecutar localmente y en el volumen persistente del nuevo proyecto al ejecutar Docker. La revisi?n muestra las 100 capturas m?s recientes. Las im?genes se env?an a Gemini ?nicamente tras la detecci?n; la c?mara de baja resoluci?n para visualizar gestos sigue circulando por el servidor del aula.
## Detener
```powershell
docker compose --env-file .env --env-file .env.lan -f compose.yaml -f compose.gpu.yaml -f compose.lan.yaml -f compose.tunnel.yaml stop
```
