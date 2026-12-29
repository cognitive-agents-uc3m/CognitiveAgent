<p align="center">
  <img src="docs/img/financiacion.jpg" alt="Logotipos del Gobierno de España, del Ministerio de Derechos Sociales, Consumo y Agenda 2030, de la Dirección General de Agenda 2030 y de la Agenda 2030" width="100%">
</p>

<h1 align="center">Cognitive Agent · Pizarra</h1>

<p align="center">
  <b>«Esto de aquí», «aquella flecha», «este valor»…</b><br>
  Un agente que escucha la clase y le explica al alumno ciego <i>a qué</i> se refiere el profesor cuando señala.
</p>

<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-profesor-009688?logo=fastapi&logoColor=white">
  <img alt="Gradio" src="https://img.shields.io/badge/Gradio-alumno-F97316?logo=gradio&logoColor=white">
  <img alt="Gemini" src="https://img.shields.io/badge/Gemini-aclaraciones-4285F4?logo=googlegemini&logoColor=white">
  <img alt="Whisper" src="https://img.shields.io/badge/Whisper-transcripción-412991">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white">
  <img alt="Accesible" src="https://img.shields.io/badge/accesible-lector%20de%20pantalla-2E7D32">
</p>

---

## ¿Qué problema resuelve?

En clase, el profesor señala constantemente: *«si sumamos **esto** con **lo de aquí**…»*. Quien ve la diapositiva o la pizarra lo entiende al momento. Un alumno ciego solo oye «esto» y «aquí».

**Cognitive Agent Pizarra** detecta esas expresiones deícticas en tiempo real y, en pocos segundos, envía al alumno una aclaración breve y concreta, lista para su lector de pantalla:

> **Profesor:** «Y este de aquí es el que hereda de la clase base».
> **Alumno recibe:** «Se refiere a la clase *Alumno*, el recuadro inferior derecho, que hereda de *Usuario*».

Funciona con **diapositivas en PDF** y con **pizarra física** (cámara + gesto de la mano).

## Cómo funciona

```mermaid
flowchart LR
    A["Profesor habla<br/>(micrófono)"] --> B["Whisper<br/>transcribe"]
    B --> C["Detección deíctica<br/>+ filtro JEV"]
    C -->|"hay PDF"| D["Diapositiva<br/>descripción + punto señalado"]
    C -->|"sin PDF"| E["Pizarra<br/>foto de la cámara + gesto"]
    D --> F["Gemini<br/>genera la aclaración"]
    E --> F
    F --> G["Alumno<br/>pantalla + lector + apuntes"]
    F --> H["Profesor<br/>ve lo que se envió"]
```

1. El profesor inicia la clase y, si quiere, sube un PDF. Al subirlo se describe cada diapositiva una sola vez.
2. Cada frase se transcribe en local con Whisper. Un detector busca expresiones como «esto», «aquí» o «esta parte», y el filtro JEV descarta las que no señalan nada.
3. El punto señalado sale del ratón sobre la diapositiva o del dedo del profesor ante la cámara (MediaPipe, en el navegador).
4. Gemini recibe la frase, la diapositiva o la foto y el punto, y devuelve una aclaración corta.
5. El alumno la recibe en su página, puede escucharla, insertarla en sus apuntes o valorarla.

## Las páginas

| Página | Para quién | Qué hace |
|---|---|---|
| `/profesor` | Profesor | Iniciar la clase, subir el PDF, micrófono, cámara, pasar diapositivas y ver las aclaraciones. |
| `/proyeccion` | Proyector | Solo la diapositiva y el puntero. Sin avisos: la clase no ve las alertas. |
| `/alertas` | Móvil del profesor | Solo las alertas: «No entendí» repetido, aclaraciones pedidas por el alumno, fallos. |
| `/revision` | Investigación | Evidencias de cada clase: latencias, prompts, fotos, conversación e interacciones. Exportable en `.zip`. |
| Página del alumno | Alumno | Aclaraciones en directo, apuntes por diapositiva y botones accesibles. |

## Para el alumno

Todo se puede hacer con teclado. Los atajos se cambian en `config/default.yaml`.

| Atajo | Acción |
|---|---|
| <kbd>F7</kbd> | Escuchar la última aclaración |
| <kbd>F8</kbd> | ¿En qué diapositiva va la clase? |
| <kbd>F9</kbd> | Insertar la aclaración en los apuntes |
| <kbd>F2</kbd> | Ir a los apuntes de la diapositiva actual |
| <kbd>F4</kbd> | «No entendí» (si se repite, avisa al profesor) |
| <kbd>Alt</kbd>+<kbd>Mayús</kbd>+<kbd>P</kbd> | Pedir una aclaración de lo último que se dijo |
| <kbd>Alt</kbd>+<kbd>Mayús</kbd>+<kbd>R</kbd> | Marcar para revisar luego (en silencio) |
| <kbd>Alt</kbd>+<kbd>Mayús</kbd>+<kbd>C</kbd> / <kbd>I</kbd> / <kbd>E</kbd> | Valorar la aclaración: correcta / insuficiente / errónea |
| <kbd>Alt</kbd>+<kbd>Mayús</kbd>+<kbd>H</kbd> | Abrir o cerrar las aclaraciones anteriores (<kbd>Esc</kbd> también cierra) |
| <kbd>Alt</kbd>+<kbd>Mayús</kbd>+<kbd>Q</kbd> | Escribir una pregunta («detállame el autómata de la izquierda»); se envía con <kbd>Intro</kbd> |

En «Aclaraciones anteriores» cada aclaración tiene su botón **Insertar en apuntes**, que la coloca en los apuntes de *su* diapositiva, no al final.

## Puesta en marcha (Windows)

**1. Instalar** (una sola vez; se puede repetir sin problema):

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1
```

Instala Miniconda, el entorno `cognitive-pizarra`, Whisper, los modelos de gestos, cloudflared y Ollama, y abre el inicio de sesión de Google Cloud. Opciones: `-Cpu` si no hay tarjeta NVIDIA y `-SinGoogle` para saltar el inicio de sesión.

**2. Claves:** copia `.env.example` como `.env` y rellénalo (proyecto de Google Cloud y clave de JEV). El `.env` **nunca** se sube al repositorio.

**3. Arrancar:**

```powershell
.\local-up.ps1 -Tunel
```

| Dirección | Qué es |
|---|---|
| `http://localhost:7870/profesor` | Profesor (y `/proyeccion`, `/alertas`, `/revision`) |
| `http://localhost:7871` | Alumno en el mismo equipo |
| `https://…trycloudflare.com` | Enlaces públicos de alumno, proyección y alertas (cambian en cada arranque y se guardan en `deploy/`) |

Sin `-Tunel` todo queda solo en el equipo. `-Cpu` hace que Whisper use el procesador. Para parar: <kbd>Ctrl</kbd>+<kbd>C</kbd>.

La guía paso a paso para alguien que no conoce el proyecto está en [`Guia_Cognitive_Agent_Pizarra.pdf`](Guia_Cognitive_Agent_Pizarra.pdf) y el manual completo en [`MANUAL_INSTALACION_Y_USO.txt`](MANUAL_INSTALACION_Y_USO.txt).

> Los archivos `Dockerfile` y `compose*.yaml` se conservan, pero la forma probada y recomendada de arrancar es `local-up.ps1`.

## Estructura

```
src/cognitive_agent/
├── domain/           Entidades, reglas y servicios (sin dependencias externas)
├── application/      Casos de uso: transcripción, aclaraciones, apuntes…
├── adapters/
│   ├── inbound/      HTTP (FastAPI), alumno (Gradio), páginas web, atajos
│   └── outbound/     Gemini, Ollama, Whisper, PDF, persistencia, evidencias
└── infrastructure/   Configuración e inyección de dependencias
modulo_pizarra/       Rectificación de la pizarra y prompt de la foto
modulo_gestos/        Detección del gesto de señalar (MediaPipe) y su evaluación
config/default.yaml   Modelos, atajos y parámetros
prompts/              Prompts versionados
tests/                Pruebas automáticas
```

Arquitectura hexagonal: el dominio no sabe nada de Gemini, Whisper ni de la web, y cada servicio externo se puede sustituir por otro (o por uno falso en las pruebas).

## Módulos

Cada módulo se puede probar por separado, sin arrancar la aplicación completa:

| Módulo | Qué hace | Dónde |
|--------|----------|-------|
| Gestos | Estima hacia qué zona de una superficie señala una persona, con una cámara normal y en el navegador | [`modulo_gestos/`](modulo_gestos/) |
| Pizarra | Banco de pruebas para clases sin PDF: foto de la pizarra, punto señalado y aclaración | [`modulo_pizarra/`](modulo_pizarra/) |
| Diapositivas | Banco de pruebas de la detección de elementos (título, tablas, diagramas, código) en cada diapositiva | [slide_detection](https://github.com/cognitive-agents-uc3m/slide_detection) |

Otras herramientas del proyecto:

- [accesibilidad_pdf](https://github.com/cognitive-agents-uc3m/accesibilidad_pdf): conversor de PDF a HTML accesible.
- [evaluador_html_accesible](https://github.com/cognitive-agents-uc3m/evaluador_html_accesible): auditoría de accesibilidad de documentos HTML.

## Pruebas

```powershell
conda run -n cognitive-pizarra python -m pytest tests -q
```

Las pruebas usan modelos falsos: no llaman a Gemini ni necesitan micrófono ni cámara.

## Privacidad

- Los alumnos aparecen anonimizados en las evidencias (`Alumno 1`, `Alumno 2`…).
- Las fotos de la pizarra solo se envían a Gemini cuando se detecta una expresión deíctica.
- Los enlaces públicos son temporales y solo exponen las rutas necesarias de cada página.
- Datos de clase (`.data/`), claves (`.env`) y enlaces (`deploy/enlace-*.txt`) están excluidos de Git.

## Financiación

Esta publicación ha sido realizada con el apoyo financiero del Ministerio de Derechos Sociales, Consumo y Agenda 2030. El contenido de dicha publicación es responsabilidad exclusiva de la entidad subvencionada y no refleja necesariamente la opinión del Ministerio de Derechos Sociales, Consumo y Agenda 2030.

Proyecto «Agentes cognitivos para una educación accesible e inclusiva en el aula universitaria» (Universidad Carlos III de Madrid, expediente 2025D373).

## Licencia

Copyright 2026 Universidad Carlos III de Madrid.

Este software se distribuye bajo la [Licencia Pública de la Unión Europea, versión 1.2 (EUPL-1.2)](LICENSE). Consulta también el fichero [NOTICE](NOTICE).
