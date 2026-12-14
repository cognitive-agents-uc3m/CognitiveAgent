# Informe de Auditoría de Accesibilidad Web
## Conforme a WCAG 2.2 Nivel AA

---

**Repositorio auditado**: https://github.com/cognitive-agents-uc3m/CognitiveAgent
**Fecha de auditoría**: 02/12/2026
**Páginas/componentes auditados**:
- `src/cognitive_agent/adapters/inbound/web/index.html` (interfaz del profesor)
- `src/cognitive_agent/adapters/inbound/web/control.html` (revisión y evidencias)
- `src/cognitive_agent/adapters/inbound/web/alertas.html` (alertas para el profesor)
- `src/cognitive_agent/adapters/inbound/web/proyeccion.html` (ventana de proyección)
- `src/cognitive_agent/adapters/inbound/gradio/student_app.py` (interfaz del alumno, Gradio)
- `modulo_pizarra/static/index.html` + `pizarra.js` (banco de pruebas de pizarra)
- `modulo_gestos/` (21 páginas HTML: index, fase1-5, demo, showcase, fase_evaluacion)
- Todos los archivos JS de `src/cognitive_agent/adapters/inbound/web/`
- `config/default.yaml` (configuración de accesibilidad)

**Realizado por**: Juan Francisco Pérez
**Versión del informe**: 1.0

---

## 1. Resumen ejecutivo

### Nivel de conformidad global

| Métrica | Valor |
|---------|-------|
| Criterios evaluados (A + AA) | 55 |
| Criterios conformes | 29 (63,0 %) |
| Criterios no conformes | 17 (37,0 %) |
| Criterios no aplicables | 9 |

### Resumen por principio

| Principio | Conformes | No conformes | No aplica |
|-----------|-----------|--------------|-----------|
| 1. Perceptible | 8 | 6 | 6 |
| 2. Operable | 14 | 6 | 0 |
| 3. Comprensible | 7 | 3 | 3 |
| 4. Robusto | 0 | 2 | 0 |
| **Total** | **29** | **17** | **9** |

### Hallazgos clave

Las interfaces principales (profesor y alumno) presentan un nivel de accesibilidad alto, verificado tanto en código como en ejecución:

- **Interfaz del profesor** (`index.html`): skip link funcional, landmarks semánticos, `aria-labelledby` (1 de 3 secciones), `aria-live`, `role="log"`, accordion ARIA, barra de progreso ARIA, `:focus-visible` con 3px y `.sr-only`. Contraste verificado en ejecución: ratio mínimo 4.76:1 (blanco sobre `#64748b`), todos los textos superan AA (4.5:1). No refluye a 320 px (genera scroll horizontal). El banner de errores se borra solo a los 12 segundos (2.2.1).
- **Interfaz del alumno** (Gradio): `role="status"` con `aria-live="polite"` (1 región), accordion con `aria-expanded`/`aria-controls`, panel de ajustes con cierre por Escape y devolución de foco, jerarquía de encabezados correcta (H1, H2, H2, H2), SpeechSynthesis con `lang="es-ES"`. Contraste verificado en ejecución: ratio mínimo 6.70:1 (botón Escuchar, blanco sobre `#1d4ed8`), todos los textos superan AA (4.5:1). Foco visible en todos los elementos interactivos (outline 3px azul/navy). **Incumplimientos**: `lang="en"` en el DOM renderizado (3.1.1); `<section class="history">` sin nombre accesible (1.3.1); textarea con label genérico "Textbox" y labels sr-only duplicados que confunden al lector de pantalla (1.3.1); 15 status-trackers de Gradio anuncian "0.0s" al lector de pantalla por usar `opacity:0` en vez de `aria-hidden` (4.1.3). **Observaciones** (no son incumplimiento): `font-size: 24px !important` en raíz y botones bloquea zoom solo-de-texto (1.4.4 se cumple con zoom de página); F7 y F2 entran en conflicto con NVDA/Firefox y los botones de atajo están ocultos con `aria-hidden` (ver nota en 2.1.4).
- **Páginas secundarias** (`alertas.html`, `control.html`): buena estructura semántica, `role="status"`. En `alertas.html`, la opacidad reducida (`#semaforo-pie{opacity:.8}`, `.antiguas ol{opacity:.7}`) baja el contraste efectivo de algunos textos por debajo de 4.5:1 (ámbar 3.24:1, rojo 3.96:1). Sin skip link, pero con `<main>` y `<h1>` (cumplen 2.4.1 por landmarks). `proyeccion.html`: sin landmarks ni encabezados (ver 2.4.1).

El módulo de gestos (`modulo_gestos/`), desarrollado como investigación del TFM, concentra la mayoría de los incumplimientos: cero atributos ARIA en sus 21 páginas, contraste insuficiente sobre fondo oscuro, campos sin etiqueta programática y funciones solo operables con ratón (carga de archivos, calibración sobre canvas, reordenación por arrastre). Las reglas CSS `font-size: 24px !important` en ambas interfaces fuerzan un tamaño fijo en todos los elementos, eliminando la jerarquía de encabezados y bloqueando el zoom solo-de-texto y la personalización. En la interfaz del alumno, aunque los encabezados usan `rem`, la raíz está fijada en 24px !important, por lo que las unidades relativas tampoco escalan.

### Recomendaciones prioritarias

1. Fijar `document.documentElement.lang = 'es'` en la interfaz del alumno para corregir 3.1.1.
2. Inyectar `aria-hidden="true"` en los status-trackers y en los spans "Textbox" sr-only de Gradio para eliminar los anuncios espurios en lectores de pantalla.
3. Corregir los ratios de contraste en `modulo_gestos/` y la opacidad en `alertas.html` (más de 20 selectores CSS por debajo de 4.5:1).
4. Corregir el reflujo de la interfaz del profesor a 320 px (scroll horizontal por anchos fijos).
5. Añadir soporte de teclado, etiquetas programáticas y `aria-live` en las páginas de `modulo_gestos/`, la interfaz del profesor y `modulo_pizarra`.

---

## 2. Metodología

### Herramientas y procesos utilizados

Se ha empleado una combinación de procesos manuales y automatizados para evaluar cada criterio del estándar:

- **Inspección de código fuente**: lectura y análisis de todos los archivos HTML, CSS, JavaScript y Python que generan interfaz web, incluyendo la configuración de accesibilidad del proyecto.
- **Consulta de documentación de frameworks**: revisión de la documentación de accesibilidad de los frameworks utilizados (Gradio, FastAPI, MediaPipe) para identificar funcionalidades ARIA incorporadas y limitaciones conocidas.
- **Verificación en navegador**: ejecución de la aplicación y pruebas manuales en navegador de las interfaces del profesor y del alumno, evaluando contraste, navegación por teclado, zoom de texto, reflujo y comportamiento con `prefers-reduced-motion`. La interfaz del alumno se verificó con Gradio 6.33.0 (versión instalada en el entorno; `requirements.txt` fija 6.5.1).
- **Criterios de referencia WCAG 2.2**: evaluación sistemática de cada criterio de conformidad A y AA con scripts de comprobación específicos por principio.

### Proceso de auditoría

1. **Detección de stack**: identificación de tecnologías (Python/FastAPI/Gradio, HTML/CSS/JS vanilla, OpenCV.js/MediaPipe).
2. **Consulta de documentación**: revisión de las guías de accesibilidad de cada framework. Gradio incorpora mejoras ARIA desde v4.0; FastAPI y MediaPipe no ofrecen guía de accesibilidad específica.
3. **Análisis exhaustivo de código**: lectura de todos los archivos con interfaz web del repositorio, organizados por módulo (interfaz del profesor, del alumno, pizarra, gestos).
4. **Verificación en ejecución**: arranque de los servidores del profesor y del alumno, pruebas manuales en navegador de contraste, teclado, zoom, reflujo, foco visible y aria-live.
5. **Mapeo a criterios WCAG**: cada hallazgo asociado a su criterio de éxito específico con severidad, frecuencia y remediación.
6. **Verificación cruzada**: consolidación de hallazgos de código y de ejecución, eliminación de duplicados y falsos positivos.

### Limitaciones

- Las herramientas automatizadas detectan aproximadamente el 30 % de los problemas de accesibilidad. El análisis manual amplía la cobertura, pero no la garantiza al 100 %.
- El módulo de gestos (`modulo_gestos/`) requiere una cámara física para su funcionamiento completo; las pruebas en ejecución de ese módulo se limitan a la carga de la interfaz y la navegación estática.

---

## 3. Resultados detallados por principio

---

### 3.1 Principio 1: Perceptible

La información y los componentes de la interfaz deben presentarse de forma que las personas usuarias puedan percibirlos.

#### Pauta 1.1 Alternativas textuales

##### 1.1.1 Contenido no textual (Nivel A) -- No conforme

Este criterio presenta 3 incumplimientos diferenciados.

*Instancia 1 -- Canvas sin alternativa textual en modulo_pizarra*
Barrera: el elemento `<canvas id="stage">` no tiene `aria-label`, `aria-labelledby` ni contenido de respaldo. Las personas que usan lector de pantalla no perciben la pizarra.
Severidad: Mayor.
Frecuencia: 1 elemento.
Ubicación: `modulo_pizarra/static/index.html:87`
Evidencia:
```html
<canvas id="stage" width="640" height="360" hidden></canvas>
<!-- Sin aria-label ni texto alternativo -->
```
Posible remediación: añadir `aria-label="Pizarra de captura"` y un elemento de respaldo textual dentro del canvas.

*Instancia 2 -- Canvas sin alternativa en modulo_gestos*
Barrera: 38 elementos `<canvas>` en 18 de las 21 páginas carecen de cualquier alternativa textual (sin `aria-label`, `aria-labelledby` ni contenido de respaldo). Las personas que usan tecnología de asistencia no pueden percibir el contenido visual de la detección de gestos ni las gráficas de resultados.
Severidad: Mayor.
Frecuencia: 38 elementos en 18 páginas.
Ubicación: todas las páginas del módulo salvo `modulo_gestos/index.html`, `demo/index.html` y `demo/tablero.html`.
Evidencia:
```html
<!-- modulo_gestos/fase1/index.html:23 y 27 -->
<canvas id="rawCanvas"></canvas>
<canvas id="rectCanvas"></canvas>
<!-- modulo_gestos/fase4/index.html:46 y 51 -->
<canvas id="rawCanvas"></canvas>
<canvas id="boardCanvas"></canvas>
<!-- modulo_gestos/fase3/evaluacion.html:68, 116 y 127 -->
<canvas id="canvas"></canvas>
<canvas id="timeline"></canvas>
<canvas id="sparklines"></canvas>
<!-- Sin aria-label, aria-labelledby ni contenido de respaldo -->
```
Posible remediación: añadir `aria-label` descriptivo a cada canvas (p. ej., `aria-label="Detección de pose corporal"`) y proporcionar una descripción textual del estado actual mediante `aria-live`.

*Instancia 3 -- Miniaturas few-shot sin alt en modulo_gestos*
Barrera: las miniaturas de ejemplos few-shot se crean como `<img>` sin atributo `alt` (`modulo_gestos/fase_evaluacion/comparar_vllm/main.js:758-760`). Las personas que usan lector de pantalla no perciben el contenido de estas imágenes.
Severidad: Menor.
Frecuencia: variable (una imagen por ejemplo añadida por el usuario).
Ubicación: `modulo_gestos/fase_evaluacion/comparar_vllm/main.js:758-760`
Posible remediación: añadir `alt="Ejemplo few-shot N"` o `alt=""` si son decorativas, con una descripción textual del nombre del archivo junto a cada miniatura.

#### Pauta 1.2 Contenido multimedia dependiente del tiempo

##### 1.2.1 Solo audio y solo vídeo (pregrabado) (Nivel A) -- No aplica

No hay contenido de audio o vídeo pregrabado en la aplicación. Los flujos de vídeo de la cámara son en directo.

##### 1.2.2 Subtítulos (pregrabado) (Nivel A) -- No aplica

No hay vídeo pregrabado con audio.

##### 1.2.3 Audiodescripción o alternativa para vídeo (pregrabado) (Nivel A) -- No aplica

No hay vídeo pregrabado.

##### 1.2.4 Subtítulos (en directo) (Nivel AA) -- No aplica

Los flujos de cámara no contienen audio con contenido informativo para subtitular; la transcripción del audio del profesor se hace mediante un componente separado (Whisper).

##### 1.2.5 Audiodescripción (pregrabado) (Nivel AA) -- No aplica

No hay vídeo pregrabado.

#### Pauta 1.3 Adaptable

##### 1.3.1 Información y relaciones (Nivel A) -- No conforme

Este criterio presenta 4 incumplimientos diferenciados.

*Instancia 1 -- Landmarks incompletos en modulo_gestos*
Barrera: 14 de las 21 páginas del módulo tienen `<header>` y `<main>` (p. ej., `fase1/index.html:10` y `:14`, `fase3/index.html:10` y `:21`). Las 7 restantes carecen de `<main>`: `index.html` (`<header>` en L229 y `<footer>` en L377), `demo/index.html` (`<header>` en L47, `<footer>` en L75), `demo/mapa.html` (`<header>` en L77), `demo/panel.html` (`<header>` en L156) y `fase_evaluacion/comparar_vllm/index.html` (`<header>` en L10, `<nav>` en L13). `demo/tablero.html` y `demo/mapa_tablero.html` no tienen ningún landmark ni `<h1>`. Los `<section>` del módulo no tienen nombre accesible, por lo que no se exponen como regiones.
Severidad: Menor.
Frecuencia: 7 de 21 páginas sin `<main>`; 2 de ellas sin ningún landmark.
Ubicación: las 7 páginas citadas.
Evidencia:
```html
<!-- modulo_gestos/index.html:228-234: header y section directamente en body, sin main -->
<body>
<header>
  <h1>Reconocimiento de Gestos Deícticos en Tiempo Real</h1>
  ...
</header>
<section>
```
Posible remediación: envolver el contenido principal en `<main>` en las 7 páginas y añadir `aria-labelledby` a los `<section>` que deban exponerse como región.

*Instancia 2 -- Labels no programáticos en modulo_gestos*
Barrera: más de 30 campos de formulario en 11 páginas carecen de etiqueta asociada programáticamente. Se dan tres patrones: (a) un `<span class="condition-label">` o `<span class="config-label">` junto al campo; (b) un `<label>` sin atributo `for` que tampoco envuelve al campo; (c) ningún texto de etiqueta.
Severidad: Mayor.
Frecuencia: 9 campos con patrón (a), 16 con patrón (b) y 8 con patrón (c), en 11 páginas.
Ubicación:
- Patrón (a): `modulo_gestos/fase2/index.html:17-18`; `fase3/index.html:24-25` y `29-30`; `fase3/evaluacion.html:21-22` y `26-27`; `fase_evaluacion/evaluacion_heuristica/index.html:92-93` y `98-99`; `demo/panel.html:168-169`; `demo/mapa.html:89-90`.
- Patrón (b): `fase_evaluacion/index.html:37-38`, `46-47`, `51-52`, `55-56` y `60-61`; `fase_evaluacion/protocolo.html:34-35`; `fase5/evaluacion.html:76-77`; `fase_evaluacion/comparar_vllm/index.html:19-20`, `27-28`, `30-31`, `32-33`, `34-35`, `41-42`, `43-44`, `47-48` y `108-109`.
- Patrón (c): `seekBar` y `speedSelect` en `fase3/evaluacion.html:71` y `73`, `fase4/evaluacion.html:75` y `77`, `fase_evaluacion/evaluacion_heuristica/index.html:143` y `145`; `txt-raw` y `txt-prompt` en `fase_evaluacion/comparar_vllm/index.html:102` y `118`.
Evidencia:
```html
<!-- modulo_gestos/fase3/index.html:24-25: span en vez de label -->
<span class="condition-label">Heurística</span>
<input type="text" id="heuristicName" class="text-input"
       placeholder="p.ej. config_base" value="config_base" />

<!-- modulo_gestos/fase_evaluacion/index.html:37-38: label sin for -->
<label class="config-label">Dwell threshold</label>
<input type="range" id="dwellSlider" min="0" max="90" value="30" class="config-slider" />

<!-- modulo_gestos/fase3/evaluacion.html:71: sin etiqueta -->
<input  type="range"  id="seekBar" min="0" max="1000" value="0" step="1" class="seek-bar" />
```
Sí están bien asociados `fase5/index.html:36` y `41`, `fase_evaluacion/captura.html:62` y `fase5/evaluacion.html:62` (`<label for="...">`).
Posible remediación: sustituir los `<span>` por `<label for="...">`, añadir `for` a los `<label>` existentes y `aria-label` a los controles sin texto visible.

*Nota sobre `control.html`*: `<section aria-labelledby="t-clase">` (`control.html:45`) toma su nombre de `<h2 id="t-clase" hidden>` (`control.html:46`). `aria-labelledby` admite referencias a elementos ocultos, de modo que la región tiene nombre accesible ("Clase") y no hay incumplimiento. El encabezado no aparece en la navegación por encabezados; si se quiere exponer, basta sustituir `hidden` por `.sr-only`.

*Instancia 3 -- Sections sin nombre accesible en interfaz del alumno y del profesor*
Barrera: la `<section class="history">` del alumno (Gradio) y las secciones `.slide-panel` (`web/index.html:410`) y `.assistant-panel` (`web/index.html:511`) del profesor carecen de `aria-label` o `aria-labelledby`. Según HTML-AAM, un `<section>` sin nombre accesible no debería exponerse como `region`, pero en la práctica algunos lectores de pantalla lo anuncian como "región" sin nombre, lo que genera ruido. Las secciones del profesor tienen `<h2>` propio (L411, L512), por lo que la relación se transmite por encabezados; la barrera principal es el anuncio inconsistente en AT.
Severidad: Menor.
Frecuencia: 3 secciones (1 en alumno, 2 en profesor).
Ubicación: `src/cognitive_agent/adapters/inbound/gradio/student_app.py` (bloque HTML inyectado); `src/cognitive_agent/adapters/inbound/web/index.html:410`, `:511`.
Evidencia (árbol de accesibilidad renderizado):
```
region [sin nombre accesible]
  button "Aclaraciones anteriores (0)" [aria-expanded="false"]
  generic "Todavia no hay aclaraciones anteriores."
  list "Aclaraciones anteriores"
```
Posible remediación: añadir `aria-labelledby` referenciando el botón del accordion, o `aria-label="Historial de aclaraciones"`.

*Instancia 4 -- Labels "Textbox" sr-only duplicados en interfaz del alumno (Gradio)*
Barrera: verificado en ejecución con lector de pantalla. Gradio genera un `<span class="sr-only">Textbox</span>` dentro de cada `<label>` que envuelve un `<textarea>`, incluso cuando el textarea ya tiene un `aria-label` descriptivo. Los textareas de "Aclaración" (`aria-label="Aclaracion"`) y "Notas" (`aria-label="Notas"`) comparten `<label>` con un span sr-only que dice "Textbox". El lector de pantalla encuentra ambos textos al explorar la estructura del formulario, anunciando "Textbox" de forma inesperada al navegar alrededor de los campos. Esto genera ruido y confusión: el usuario oye "Textbox" sin entender a qué campo se refiere.
Severidad: Menor.
Frecuencia: 2 instancias (Aclaración, Notas). El componente `historial_cid` está oculto (`display: none !important`, `aria-hidden="true"`, `tabindex="-1"`) y no cuenta.
Ubicación: `src/cognitive_agent/adapters/inbound/gradio/student_app.py` (componentes `gr.Textbox`)
Evidencia (DOM renderizado):
```html
<label class="svelte-1hguek3 container show_textbox_border">
  <span class="svelte-jdcl7l hide sr-only">Textbox</span> <!-- Gradio default -->
  <div class="input-container">
    <textarea aria-label="Aclaración"></textarea> <!-- label correcto en aria-label -->
  </div>
</label>
```
Posible remediación: inyectar JavaScript post-renderizado que elimine o marque con `aria-hidden="true"` los spans `.sr-only` cuyo texto sea "Textbox" cuando el textarea hermano ya tenga `aria-label`. Alternativa: establecer `label=""` (cadena vacía) en los componentes `gr.Textbox` para evitar que Gradio genere el texto por defecto.

##### 1.3.2 Secuencia significativa (Nivel A) -- Conforme

El orden del DOM refleja el orden visual en todas las páginas. El contenido se lee en secuencia lógica al linearizar.

##### 1.3.3 Características sensoriales (Nivel A) -- Conforme

Las instrucciones no dependen exclusivamente de características sensoriales. Los atajos de teclado se documentan con elementos `<kbd>`, los estados se comunican con texto además de color.

##### 1.3.4 Orientación (Nivel AA) -- Conforme

No se fuerza orientación específica en ninguna página. No hay reglas CSS que restrinjan `@media (orientation: ...)` bloqueando una orientación.

##### 1.3.5 Identificar el propósito de la entrada (Nivel AA) -- No aplica

Ningún campo de la aplicación recoge datos de la persona usuaria incluidos en la lista de propósitos de entrada de WCAG (nombre, correo, teléfono, dirección, etc.). El único campo sensible es la API key de `modulo_gestos/fase_evaluacion/comparar_vllm/index.html:42` (`<input type="password" id="inp-apikey">`), que no corresponde a ningún propósito de esa lista.

#### Pauta 1.4 Distinguible

##### 1.4.1 Uso del color (Nivel A) -- No conforme

Barrera: en `modulo_gestos/`, las líneas temporales de detección se dibujan en `<canvas>` con segmentos que solo se distinguen por su color de relleno. Las leyendas sí llevan texto junto a cada punto de color, pero la correspondencia entre leyenda y segmento depende únicamente del color: no hay patrón, forma ni rótulo sobre el segmento. El detalle textual de cada tramo solo aparece al pasar el ratón (`timelineInfo`), y en `fase3/evaluacion.html` y `fase_evaluacion/evaluacion_heuristica/index.html` ni siquiera eso. Además, la leyenda de `fase3/index.html` usa el mismo color (`#FFD700`) para dos significados distintos (L77 "Partial" y L81 "Vector muñeca→índice").
Severidad: Mayor.
Frecuencia: 6 líneas temporales en 5 páginas.
Ubicación: `modulo_gestos/fase3/evaluacion.html:116`; `fase5/evaluacion.html:90`; `fase_evaluacion/captura.html:90`; `fase_evaluacion/index.html:105` y `109`; `fase_evaluacion/evaluacion_heuristica/index.html:188`.
Evidencia:
```javascript
// modulo_gestos/fase3/evaluacion_main.js:498-501: el estado se codifica solo con fillStyle
this._timeline.forEach(f => {
  ctx.fillStyle = MODE_COLORS[f.mode] ?? MODE_COLORS.lost;
  ctx.fillRect((f.t / dur) * W, 3, segW, H - 6);
});
```
```html
<!-- modulo_gestos/fase5/evaluacion.html:86-88: la leyenda tiene texto, pero se empareja con el canvas solo por color -->
<span class="legend-item"><span class="legend-dot" style="background:#1a1a2a;border:1px solid #333"></span> Sin gesto</span>
<span class="legend-item"><span class="legend-dot" style="background:#7a5a00"></span> Dwell acumulando</span>
<span class="legend-item"><span class="legend-dot" style="background:#4DFF88"></span> Confirmado</span>
```
Posible remediación: añadir a los segmentos un patrón o altura distinta por estado, ofrecer la misma información en una tabla de tramos (inicio, fin, estado) y usar colores distintos para significados distintos.

##### 1.4.2 Control del audio (Nivel A) -- Conforme

El audio de las aclaraciones se reproduce mediante `SpeechSynthesis`. El modo por defecto requiere pulsar el botón "Escuchar"; si el alumno desactiva el aviso sonoro en ajustes, cada aclaración nueva dispara la lectura automática (`solicitarLecturaAutomatica`, `student_app.py:609-615`). En ambos modos la reproducción la inicia una acción del usuario (pulsar el botón o haber configurado la preferencia). No existe botón de parada independiente (`speechSynthesis.cancel()` solo se ejecuta al iniciar otra locución), pero la lectura no comienza sin intervención previa del usuario. El sonido de alerta en `alertas.html` requiere activación explícita con el botón de sonido (`aria-pressed`).
Observación: añadir un control de detener la lectura mejoraría la experiencia.

##### 1.4.3 Contraste mínimo (Nivel AA) -- No conforme

Barrera: en `modulo_gestos/`, más de 20 selectores CSS aplican a texto de tamaño normal colores oscuros (`#333`, `#3a3a5e`, `#3a3a6a`, `#444`, `#4a4a70`, `#555`, `#5050a0`, `#666`) sobre el fondo de página `#0f1117` o el de panel `#161625`, por debajo del mínimo de 4.5:1.
En `alertas.html`, la opacidad reducida baja el contraste efectivo por debajo de 4.5:1: `#semaforo-pie{opacity:.8}` da 3.24:1 en ámbar y 3.96:1 en rojo; `.antiguas ol{opacity:.7}` reduce aún más los textos de alertas antiguas.
Las interfaces del profesor y del alumno, verificadas en ejecución, superan el mínimo AA en todos los textos (ratios entre 4.76:1 y 17.74:1).
Severidad: Crítica.
Frecuencia: más de 20 selectores en 11 hojas de estilo de `modulo_gestos`; opacidad en 2 reglas de `alertas.html`.
Evidencia representativa:
```css
/* modulo_gestos/fase1/style.css:16 (fondo de body #0f1117, L4) */
.subtitle  { font-size: 0.8rem; color: #5050a0; margin-top: 0.25rem;
/* modulo_gestos/fase3/style.css:286-288 */
.table-note { color: #444; }
/* modulo_gestos/fase_evaluacion/style.css:35 */
.drop-hint  { font-size: 0.78rem; color: #3a3a5e; margin-top: 0.25rem; }
```

Selectores y colores verificados contra el CSS. Ratios calculados con la fórmula de luminancia relativa WCAG 2.x.

| # | Selector | Color | Fondo base | Ubicación | Ratio |
|---|----------|-------|-------|-----------|-------------|
| 1 | `.subtitle`, `.nav-link` | #5050a0 | #0f1117 | `fase1/style.css:16`, `fase3/style.css:16`, `fase4/style.css:17` y `20`, `fase_evaluacion/style.css:16` y `19` | 2.69:1 |
| 2 | `.table-note` | #444 | #0f1117 | `fase2/style.css:186-188`, `fase3/style.css:286-288` | 1.94:1 |
| 3 | `header .meta` | #4a4a70 | #0f1117 | `modulo_gestos/index.html:37-40` | 2.25:1 |
| 4 | `.condition-label` | #5050a0 | #161625 | `fase2/style.css:34-36`, `fase3/evaluacion.css:221-223` | 2.55:1 |
| 5 | `.condition-label` | #555 | #0f1117 | `fase4/evaluacion.css:17-19` | 2.53:1 |
| 6 | `.session-detail`, `.btn-ghost` | #666 | #0f1117 | `fase3/style.css:253-255`, `fase4/style.css:48` | 3.29:1 |
| 7 | `.drop-hint`, `.section-hint`, `.param-hint`, `.order-hint`, `.curve-hint`, `.config-hint` | #3a3a5e | #0f1117 | `fase_evaluacion/style.css:35`, `59`, `74`, `89` y `223`; `fase_evaluacion/protocolo.css:6` | 1.75:1 |
| 8 | `.preview-table th`, `.ready-sub`, `.region-counter`, `.key-hint`, `.fewshot-empty` | #3a3a6a | #0f1117 | `fase_evaluacion/style.css:110`; `fase_evaluacion/protocolo.css:29`, `71` y `87`; `fase_evaluacion/comparar_vllm/style.css:189` | 1.79:1 |
| 9 | `.canvas-hint`, `.metrics-table .empty`, `.view-hint` | #333 | #0f1117 | `fase4/style.css:106` y `143`; `fase5/style.css:167` y `260`; `fase4/evaluacion.css:137` | 1.49:1 |
| 10 | `.reload-btn`, `.badge` | #555 | #0f1117 / #161625 | `fase_evaluacion/style.css:49-51`; `fase_evaluacion/captura.css:66-68` (fondo propio `#161625` en captura) | 2.53:1 / 2.40:1 |
| 11 | `.badge-off`, `.drop-hint` | #444 | #0f1117 / #161625 | `fase4/style.css:80`, `fase_evaluacion/captura.css:71` (fondo `#161625`); `fase4/evaluacion.css:58` | 1.94:1 / 1.83:1 |

Posible remediación común: elevar la luminosidad de los colores de texto hasta alcanzar al menos 4.5:1 contra el fondo, comprobando cada par con una herramienta de contraste.

##### 1.4.4 Cambio de tamaño del texto (Nivel AA) -- Conforme

El texto se puede ampliar al 200% sin pérdida de contenido ni de funcionalidad mediante el zoom de página del navegador (técnica G142). Verificado en ejecución.
Observación: las reglas CSS `body, body * { font-size: 24px !important; }` en `index.html` y `html { font-size: 24px !important; }` en `student_app.py` impiden el zoom solo-de-texto y la personalización vía hojas de estilo de usuario. Aunque el criterio se satisface con el zoom de página, sustituir estas reglas por valores relativos (`rem`/`em`) sin `!important` y sin fijar la raíz mejoraría la experiencia de usuarios que dependen del zoom solo-de-texto o de hojas de estilo personalizadas.
Ubicación: `src/cognitive_agent/adapters/inbound/web/index.html:18-19`; `src/cognitive_agent/adapters/inbound/gradio/student_app.py:36` (selector `html, body, .gradio-container`) y `:43` (botones). La regla de `:57` es `font-size: 2rem` del `h1`, no 24px.

##### 1.4.5 Imágenes de texto (Nivel AA) -- Conforme

No se usan imágenes de texto para transmitir información en las interfaces principales. En `modulo_gestos/`, se dibuja texto en canvas con `fillText` (matriz de confusión en `fase_evaluacion/main.js:440-481`, curvas en `:560-612`, y gráficas en `analisis_gesto_main.js` y `protocolo_main.js`), pero son visualizaciones de datos donde el texto forma parte de la gráfica, lo que queda cubierto por la excepción de visualización de datos.

##### 1.4.10 Reflujo (Nivel AA) -- No conforme

WCAG 1.4.10 exige que el contenido sea legible sin scroll horizontal a 320 CSS px de ancho (equivalente a zoom 400 % sobre un viewport de 1280 px).

Alcance: las interfaces del profesor y del alumno se han verificado en ejecución a 320 px. `control.html`, `alertas.html`, `proyeccion.html`, `modulo_pizarra` y las 21 páginas de `modulo_gestos/` se han evaluado por inspección de código (CSS y layout).

**Interfaz del alumno (Gradio)**: verificado en ejecución a 320 px. Refluye correctamente en una columna sin scroll horizontal (`scrollWidth` = `clientWidth` = 320). Conforme.

**Interfaz del profesor** (`index.html`): verificado en ejecución a 320 px. Genera scroll horizontal (366 px de contenido en 320 px de viewport en estado normal). Elementos que desbordan:
- `#btn-proyectar` (`web/index.html:465`): borde derecho en 366 px.
- `.description-actions` con `#copy-html-btn` y `#bbox-debug-btn` (`web/index.html:474-480`): fila sin `flex-wrap`, hasta 336 px.
- Con el aviso de salud de `comprobarSalud()` (`web/index.html:1573-1575`), el contenido alcanza 544 px por la cadena `<code>` que no se puede partir.
Nota: `.saltar` está fuera de pantalla (`left:-9999px`) y no genera scroll; `#errores` vacío no ocupa; `#pdf-input` mide 195 px.
Severidad: Mayor.
Ubicación: `src/cognitive_agent/adapters/inbound/web/index.html` y sus hojas de estilo.
Posible remediación: aplicar `max-width: 100%; box-sizing: border-box` a los elementos que desbordan, añadir `flex-wrap: wrap` a `.description-actions` y partir la cadena del aviso de salud con `word-break: break-all` en el `<code>`.

##### 1.4.11 Contraste no textual (Nivel AA) -- No conforme

Barrera: los bordes de campos de formulario no alcanzan 3:1 contra el fondo adyacente en varias interfaces.
En `modulo_gestos/`: colores oscuros (`#333` sobre `#1a1a2e`; `#2a2a3e` sobre `#161625`) con ratios de 1.28:1 a 1.35:1.
Fuera de `modulo_gestos/`: `#b7c4d6` sobre blanco 1.77:1 (`web/index.html:291`); `#cbd5e1` sobre blanco 1.48:1 (`student_app.py:185`, `web/control.html:14`); `#94a3b8` sobre blanco 2.56:1 (`student_app.py:323`); `#d8dce3` sobre `#f4f5f7` 1.26:1 (`modulo_pizarra/static/index.html:48`).
Severidad: Mayor.
Frecuencia: 6 selectores en modulo_gestos y 5 en las interfaces principales.
Ubicación: `modulo_gestos/fase2/style.css:53-57`; `fase3/style.css:29-33` y `41-45`; `fase_evaluacion/style.css:75-76` y `81-82`; `fase5/evaluacion.css:111-113`; `web/index.html:291`; `student_app.py:185,323`; `web/control.html:14`; `modulo_pizarra/static/index.html:48`.
Evidencia:
```css
/* modulo_gestos/fase3/style.css:29-33 */
.text-input {
  background: #1a1a2e;
  border: 1px solid #333;
/* modulo_gestos/fase_evaluacion/style.css:75-76 */
.param-input {
  background: #161625; border: 1px solid #2a2a3e; color: #9ab4f5;
```
Posible remediación: elevar el color del borde hasta alcanzar 3:1 contra el fondo adyacente.

##### 1.4.12 Espaciado de texto (Nivel AA) -- Conforme

Conforme. Al aplicar los valores de prueba del criterio (line-height 1.5x, letter-spacing 0.12em, word-spacing 0.16em, margin-bottom en párrafos 2x) no se pierde contenido ni funcionalidad en ninguna de las interfaces.
Observación: `student_app.py` declara `letter-spacing: 0 !important` (L59) y `line-height: 1.55 !important` (L188). Un `!important` del usuario en la cascada CSS tiene prioridad sobre el del autor, y el `line-height: 1.55` ya supera el valor de prueba de 1.5x. Se recomienda eliminar el `!important` de ambas declaraciones para facilitar la personalización sin necesidad de sobreescritura explícita.

##### 1.4.13 Contenido en hover o foco (Nivel AA) -- Conforme

Verificado en ejecución: el panel de ajustes de la interfaz del alumno se despliega al pulsar el botón "Ajustes", se cierra con Escape y devuelve el foco al botón de origen. No bloquea la interacción con el contenido subyacente. Los tooltips y menús emergentes son controlables.

---

### 3.2 Principio 2: Operable

Los componentes de la interfaz y la navegación deben ser operables.

#### Pauta 2.1 Accesible por teclado

##### 2.1.1 Teclado (Nivel A) -- No conforme

Barrera: en `modulo_gestos/`, la interfaz del profesor y `modulo_pizarra`, varias funciones solo se pueden operar con ratón. Los botones nativos (`<button>`) si responden a teclado.
- Carga de archivos: en 8 páginas la zona de carga es un `<section id="dropZone">` (un `<div>` en `comparar_vllm`) con listener `click`, no focusable (sin `tabindex` ni rol), y el `<input type="file">` está oculto con `display:none` o `hidden`. No hay botón alternativo.
- Calibración: las cuatro esquinas de la pizarra se marcan con clic sobre el canvas (`src/modules/homografia/calibration.js:15`, `fase_evaluacion/comparar_vllm/main.js:322`). En `fase1/main.js:46` la consulta de coordenadas también es solo por clic sobre `rectCanvas`.
- Orden de regiones: los chips de `fase_evaluacion/index.html:69` solo se reordenan arrastrando (`fase_evaluacion/main.js:94-126`).
- Líneas temporales: el detalle de cada tramo solo se muestra con `mousemove` (`fase_evaluacion/main.js:88`, `fase_evaluacion/captura_main.js:283`, `fase5/evaluacion_main.js:391`).
En todo `modulo_gestos/` solo existen 2 listeners `keydown`: `fase_evaluacion/comparar_vllm/main.js:832` (flechas y Enter) y `fase_evaluacion/protocolo_main.js:143` (Espacio, Retroceso, Escape). Este último llama a `preventDefault()` sobre Espacio a nivel de documento sin comprobar dónde está el foco, lo que impide activar con Espacio un botón enfocado.
Severidad: Crítica.
Frecuencia: 8 zonas de carga en modulo_gestos más 2 labels con input file oculto en `comparar_vllm/index.html:79` y `:123`; calibración sobre canvas en modulo_gestos; calibración de la proyección por clic en la interfaz del profesor (`web/gestures.js:95`, canvas `aria-hidden` en `web/index.html:571`); puntero sobre diapositiva (`web/index.html:1415`, `web/slide-coordinates.js:28`); señalado y marca en `web/proyeccion.html:167-181` (solo mousemove y clic sobre `#stage`); calibración y ampliación en modulo_pizarra (`modulo_pizarra/static/pizarra.js:182`, `:563`); 1 lista reordenable y las líneas temporales de 3 páginas.
Ubicación (zonas de carga): `modulo_gestos/fase3/evaluacion.html:47-52`; `fase4/evaluacion.html:38`; `fase5/evaluacion.html:25`; `fase_evaluacion/index.html:20-25`; `fase_evaluacion/captura.html:25-30`; `fase_evaluacion/analisis_gesto.html:63`; `fase_evaluacion/evaluacion_heuristica/index.html:119`; `fase_evaluacion/comparar_vllm/index.html:64-68`.
Evidencia:
```html
<!-- modulo_gestos/fase3/evaluacion.html:47-52 -->
<section id="dropZone" class="drop-zone">
  <div class="drop-icon">↑</div>
  <p class="drop-label">Arrastra un vídeo o imagen aquí</p>
  <p class="drop-hint">o haz clic · MP4, MOV, WebM, JPG, PNG…</p>
  <input type="file" id="fileInput" accept="video/*,image/*" style="display:none" />
</section>
```
```javascript
// modulo_gestos/fase3/evaluacion_main.js:111: solo click, sin keydown
this.dropZone.addEventListener('click', () => this.fileInput.click());
// modulo_gestos/src/modules/homografia/calibration.js:15: calibración solo con ratón
this.canvas.addEventListener('click', this._clickHandler);
```
Posible remediación: sustituir las zonas de carga por un `<button>` (o añadirles `role="button"`, `tabindex="0"` y activación con Enter y Espacio); ofrecer campos numéricos o teclas de flecha para fijar las esquinas de calibración; añadir botones "Subir" y "Bajar" a los chips de región; limitar el `preventDefault()` de Espacio a cuando el foco no está en un control.

##### 2.1.2 Sin trampas para el teclado (Nivel A) -- Conforme

No se encontraron trampas de teclado. Verificado en ejecución: en la interfaz del alumno (Gradio), el panel de ajustes se cierra con Escape y la navegación por Tab recorre todos los controles sin quedar atrapada. En la interfaz del profesor, la navegación por Tab recorre todos los controles sin quedar atrapada.

##### 2.1.4 Atajos de teclado de carácter (Nivel A) -- No conforme

Barrera: en `proyeccion.html`, la tecla `F` (un solo carácter) activa el modo pantalla completa como atajo global. WCAG 2.1.4 exige que los atajos de un solo carácter puedan desactivarse, remapearse o solo se activen con foco en el componente. Este atajo captura la tecla globalmente sin opción de desactivación.
Severidad: Mayor.
Frecuencia: 1 atajo.
Ubicación: `src/cognitive_agent/adapters/inbound/web/proyeccion.html:131`
Evidencia:
```javascript
document.addEventListener('keydown', (e) => {
  // ...
  else if (e.key === 'f' || e.key === 'F') { e.preventDefault(); toggleFullscreen(); }
});
```
Posible remediación: condicionar el atajo a que el foco esté en un elemento concreto, o requerir un modificador (p. ej., Ctrl+F o Alt+F), o proporcionar un mecanismo de desactivación.

*Nota informativa sobre F7 y F2 en la interfaz del alumno (Gradio), fuera del alcance de 2.1.4*: las teclas de función no son teclas de carácter (letras, números, puntuación o símbolos), por lo que estos atajos no incumplen 2.1.4 ni cuentan en la frecuencia de este criterio. Se documentan por su impacto práctico. F7 (`listen_clarification`) y F2 (`jump_to_slide_notes`) entran en conflicto con funciones de tecnologías de asistencia: F7 activa el cursor de navegación por teclado en Firefox y se usa en algunos perfiles de NVDA; F2 es "pasar la siguiente tecla a la aplicación" en NVDA. No existen alternativas Alt+Shift para estas dos funciones (las combinaciones Alt+Shift de `config/default.yaml` corresponden a otras acciones). El botón de F2 (`jump_to_slide_notes`) está oculto (`aria-hidden="true"`, `display:none`), pero el botón de F7 (`escuchar-btn`, `student_app.py:799`) es visible cuando hay una aclaración disponible. Los botones de F8 y F9 también están ocultos.
Recomendación: asignar alternativas Alt+Shift a F7, F2, F4, F8 y F9 (como los siete atajos que ya usan Alt+Shift), hacer visibles los botones (al menos como `.sr-only`) e incluir `aria-keyshortcuts`.

#### Pauta 2.2 Tiempo suficiente

##### 2.2.1 Tiempo ajustable (Nivel A) -- No conforme

Barrera: en la interfaz del profesor, la función `fallar()` vacía el banner de errores `#errores` (`role="alert"`, `index.html:406`) a los 12 segundos de mostrarlo. Los mensajes de error indican qué ha fallado y cómo resolverlo, de modo que no son contenido accesorio. La persona usuaria no puede desactivar, ajustar ni ampliar ese límite, y el mensaje no queda disponible en ningún otro sitio. Quien lee despacio, usa magnificador o está atendiendo a la clase puede perderlo.
El texto de ayuda de `proyeccion.html` también desaparece a los 12 segundos (`proyeccion.html:182`), pero es informativo y no necesario para operar la interfaz, por lo que no incumple.
Severidad: Menor.
Frecuencia: 1 mecanismo, aplicado a todos los mensajes de error de la interfaz del profesor.
Ubicación: `src/cognitive_agent/adapters/inbound/web/index.html:615-621`
Evidencia:
```javascript
const fallar = (m) => {
  $('errores').textContent = m || '';
  if (m) {
    $('errores').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    setTimeout(() => { $('errores').textContent = ''; }, 12000);
  }
};
```
Posible remediación: mantener el mensaje hasta que la persona usuaria lo cierre con un botón "Cerrar" o hasta la siguiente acción con éxito, en lugar de borrarlo por tiempo.

##### 2.2.2 Pausar, detener, ocultar (Nivel A) -- Conforme

La animación de parpadeo del semáforo rojo en `alertas.html` se desactiva con `prefers-reduced-motion: reduce`. Las animaciones de entrada de tarjetas también respetan esta preferencia. En `modulo_gestos/`, 7 animaciones infinitas (indicadores de grabación y gesto en `fase_evaluacion/protocolo.css:34,46`, `fase4/style.css:53`, `fase5/style.css:53,138`, `demo/panel.html:100`, `demo/mapa.html:57`) no respetan `prefers-reduced-motion`, pero son indicadores que inicia y detiene el usuario, por lo que el criterio se cumple. Recomendación: añadir `prefers-reduced-motion: reduce` a estas animaciones.

#### Pauta 2.3 Convulsiones y reacciones físicas

##### 2.3.1 Tres destellos o por debajo del umbral (Nivel A) -- Conforme

La animación del semáforo rojo (`animation: late 1.2s ease-in-out infinite; 50%{opacity:.35}`) es un ciclo suave de opacidad a 0.83 Hz, por debajo del umbral de 3 Hz. Respeta `prefers-reduced-motion`.

#### Pauta 2.4 Navegable

##### 2.4.1 Saltar bloques (Nivel A) -- Conforme

El criterio exige un mecanismo para saltar bloques de contenido repetido entre páginas. La interfaz del profesor tiene skip link funcional (verificado en ejecución). La interfaz del alumno (Gradio) tiene encabezado H1 accesible. `alertas.html`, `control.html` y `modulo_pizarra` tienen `<main>` y `<h1>`. 19 de las 21 páginas de `modulo_gestos/` tienen `<main>` o `<h1>`.
Las 3 páginas restantes (`proyeccion.html`, `demo/mapa_tablero.html`, `demo/tablero.html`) carecen de skip link, landmark y encabezado, pero tampoco tienen bloques de contenido repetido que saltar: `proyeccion.html` solo contiene imagen, punto y dos textos sin elementos enfocables; `demo/tablero.html` y `demo/mapa_tablero.html` tienen una cabecera mínima con un solo botón. La ausencia de `<main>` y `<h1>` en estas páginas se documenta bajo 1.3.1 (instancia 1).
Observación: añadir `<main>` a estas páginas mejoraría la navegación por landmarks aunque no sea obligatorio por 2.4.1.

##### 2.4.2 Titulado de páginas (Nivel A) -- Conforme

Todas las páginas tienen `<title>`. Títulos reales: "Cognitive Agent" (`index.html:6`, profesor), "Revisión y evidencias · Pizarra" (`control.html:3`), "Alertas · Pizarra" (`alertas.html:3`), "Proyección · Pizarra" (`proyeccion.html:3`), "Aclaración con pizarra" (`modulo_pizarra/static/index.html:6`) y "Cognitive Agent" en la interfaz del alumno (`gr.Blocks(title="Cognitive Agent")`, `student_app.py:1357`). Las 21 páginas de `modulo_gestos/` tienen títulos distintos y descriptivos (p. ej., "Comparación VLLM · Gestos Deícticos").

Observación: las interfaces del profesor y del alumno comparten el título "Cognitive Agent", que identifica la aplicación, pero no el rol de cada página. Se sirven como aplicaciones separadas en puertos distintos y cada una es la página principal de la suya, por lo que no se considera incumplimiento. Aun así, quien tenga ambas abiertas no las distingue por la pestaña ni por el anuncio del lector de pantalla. Recomendación: "Cognitive Agent · Profesor" y "Cognitive Agent · Alumno".

##### 2.4.3 Orden del foco (Nivel A) -- Conforme

El orden de tabulación sigue el orden visual en las interfaces principales. No hay manipulación de `tabindex` con valores positivos. Verificado en ejecución: en la interfaz del alumno (Gradio), el orden de Tab es lógico: ajustes, aclaración (textarea, botón Pedir aclaración), botones de valoración, pregunta (input, botón), accordion, notas (textarea, botones de descarga). En la interfaz del profesor, el tab inicial sigue: skip link, Iniciar sesión; con sesión activa: skip link, PDF, controles de diapositiva, asistente, cámara (Iniciar sesión se deshabilita al activar la sesión).

##### 2.4.4 Propósito de los enlaces (en contexto) (Nivel A) -- Conforme

Los enlaces tienen texto descriptivo o `aria-label` que describe su propósito en contexto.

##### 2.4.5 Múltiples vías (Nivel AA) -- No conforme

Barrera: las páginas `/control` y `/alertas` se sirven como rutas HTTP, pero `index.html` no enlaza a ellas (el único `<a>` es el skip link). En `modulo_gestos/`, el índice enlaza solo 13 de las 20 páginas restantes; otras como `fase_evaluacion/captura.html` o `fase3/evaluacion.html` solo se alcanzan por un único enlace de `<nav>`. No existe buscador ni mapa del sitio.
Severidad: Menor.
Frecuencia: 2 páginas del profesor sin segunda vía; 3 páginas de modulo_gestos sin ningún enlace entrante (`demo/index.html`, `fase4/evaluacion.html`, `fase_evaluacion/analisis_gesto.html`) y 6 con un único enlace entrante (4 solo desde el índice: `fase1/index.html`, `fase2/index.html`, `fase_evaluacion/comparar_vllm/index.html`, `showcase/index.html`; y 2 desde una sola página: `fase5/evaluacion.html`, `fase_evaluacion/captura.html`).
Posible remediación: enlazar `/control` y `/alertas` desde la interfaz del profesor, y completar el índice de `modulo_gestos/` o añadir una navegación común.

##### 2.4.6 Encabezados y etiquetas (Nivel AA) -- Conforme

Los encabezados describen correctamente el contenido que introducen. 1 de 3 secciones principales de `index.html` usa `aria-labelledby` (la sección de cámara, L548); las otras dos (`slide-panel`, `assistant-panel`) carecen de nombre accesible (ver 1.3.1 instancia 3).

##### 2.4.7 Foco visible (Nivel AA) -- No conforme

Barrera: en `modulo_gestos/`, 10 instancias de `outline: none` en 8 archivos eliminan el indicador de foco del navegador en sliders, selects y campos de texto. Los sliders `.config-slider` (5 instancias) y el select `.param-select` no reciben ningún indicador sustitutivo: al enfocarlos con teclado no hay cambio visible. Los campos `.text-input`, `.distance-input` y `.param-input` solo tienen como sustituto un cambio de `border-color` en un borde de 1px (4 reglas `:focus`). En la interfaz del profesor, los botones de modo (`#mode-diapositiva`, `#mode-pizarra`) tienen outline `#1a73e8` hacia dentro (`outline-offset:-3px`, L335) que sobre el fondo del botón pulsado (`#1d4ed8` o `#b45309`) da ratios de 1.49:1 y 1.11:1, insuficientes. `.text-message-input:focus` (`web/index.html:295`) tiene `outline: 3px solid rgba(37,99,235,0.2)` más cambio de `border-color` a `#2563eb`, lo que sí proporciona indicador visible. `.session-title-input` (`index.html:53`) tiene `outline: none` pero el campo nace oculto (`disabled hidden`, L399-400) y nunca se muestra, por lo que no cuenta.
En las interfaces principales, verificado en ejecución: la interfaz del profesor muestra un indicador `:focus-visible` de 3px azul sólido (`#2563eb`) claramente perceptible en la mayoría de controles, pero los botones de modo tienen indicador insuficiente cuando están pulsados. La interfaz del alumno (Gradio) presenta un borde azul de 2-3px en todos los elementos interactivos.
Severidad: Mayor.
Frecuencia: 10 instancias `outline: none` en `modulo_gestos` (8 archivos); 6 sin sustituto visible. Foco insuficiente en los 2 botones de modo del profesor (`index.html:335`).
Ubicación: `modulo_gestos/demo/mapa.html:38`; `demo/panel.html:70`; `fase_evaluacion/style.css:78`, `84` y `205`; `fase2/style.css:63`; `fase3/style.css:37` y `51`; `fase5/style.css:90`; `fase5/evaluacion.css:174`. Reglas `:focus`: `fase_evaluacion/style.css:80`; `fase2/style.css:66`; `fase3/style.css:40` y `54`.
Evidencia:
```css
/* modulo_gestos/fase5/style.css:82-90: slider sin indicador de foco */
.config-slider {
  ...
  outline: none;
/* modulo_gestos/fase_evaluacion/style.css:75-80: unico sustituto, cambio de color de borde */
.param-input {
  ...
  outline: none;
.param-input:focus { border-color: #4a4a7a; }
```
Posible remediación: sustituir `outline: none` por `:focus-visible { outline: 3px solid #5b9bff; outline-offset: 2px; }` con un color que contraste contra el fondo oscuro (ratio 3:1 mínimo).

##### 2.4.11 Foco no oscurecido (mínimo) (Nivel AA, WCAG 2.2) -- Conforme

`proyeccion.html` usa `position: fixed` en 4 elementos (`#stage`, `#dot`, `#message`, `#help`), pero esta página no tiene controles interactivos que reciban foco por teclado, por lo que no hay riesgo de oscurecimiento. En la interfaz del alumno, el panel de ajustes se despliega como overlay, pero no cubre los elementos que reciben foco al navegar por teclado; al cerrarse con Escape, devuelve el foco correctamente al botón "Ajustes".

#### Pauta 2.5 Modalidades de entrada

##### 2.5.1 Gestos del puntero (Nivel A) -- Conforme

Las interacciones del puntero son de un solo punto (clic). La calibración de pizarra usa clics secuenciales, no gestos multitoque.

##### 2.5.2 Cancelación del puntero (Nivel A) -- Conforme

Los eventos se procesan en `click` (no en `mousedown`), permitiendo cancelación.

##### 2.5.3 Etiqueta en el nombre (Nivel A) -- Conforme

Las etiquetas visibles coinciden con los nombres accesibles. P. ej., "Activar sonido" en `alertas.html` con `aria-pressed`.

##### 2.5.4 Actuación por movimiento (Nivel A) -- Conforme

No se requiere movimiento del dispositivo para operar funcionalidades de las interfaces del profesor ni del alumno.

Nota sobre `modulo_gestos/`: las demos (`demo/panel.html`, `demo/mapa.html`) y las fases 3 a 5 sí se operan con movimiento de la persona captado por cámara: apuntar a una región y mantener el gesto durante el tiempo de permanencia (`src/modules/semantica/dwell.js`) confirma la selección, y no hay control equivalente por interfaz. El criterio 2.5.4 cubre también el movimiento del usuario detectado por sensores, pero exime los casos en que el movimiento es esencial para la función. Aquí lo es: el objeto del módulo es precisamente investigar y demostrar el reconocimiento de gestos deícticos, y sustituirlo por un control convencional invalidaría la actividad. Se aplica la excepción de esencialidad y el criterio se mantiene conforme.

##### 2.5.7 Movimientos de arrastre (Nivel AA, WCAG 2.2) -- No conforme

Barrera: en `modulo_gestos/fase_evaluacion/index.html`, el orden de las regiones del protocolo solo se puede cambiar arrastrando los chips (`draggable = true`); la propia página lo indica en L68 ("arrastra para reordenar según tu protocolo") y no hay botones ni otra alternativa de un solo puntero sin arrastre. Las zonas de carga de archivos del módulo no incumplen este criterio: todas admiten clic además de arrastre (ver 2.1.1 para su falta de soporte de teclado).
Severidad: Menor.
Frecuencia: 1 interacción en 1 página.
Ubicación: `modulo_gestos/fase_evaluacion/index.html:68-69`; `modulo_gestos/fase_evaluacion/main.js:94-126`.
Evidencia:
```html
<!-- modulo_gestos/fase_evaluacion/index.html:69 -->
<div id="regionOrder" class="region-order"></div>
```
```javascript
// modulo_gestos/fase_evaluacion/main.js:97-108
const chip       = document.createElement('div');
chip.className   = 'region-chip';
chip.draggable   = true;
...
container.addEventListener('dragstart', e => {
```
Posible remediación: añadir a cada chip botones "Subir" y "Bajar", o un `<select>` de posición.

##### 2.5.8 Tamaño del objetivo mínimo (Nivel AA, WCAG 2.2) -- Conforme

Los thumbs de los sliders `.config-slider` (`<input type="range">`) en `modulo_gestos/` miden 13x13px en las demos y 14x14px en el resto, por debajo de 24x24 CSS pixels. Sin embargo, aplica la excepción de espaciado: los sliders están aislados (sus vecinos son `<span>` o `<label>` no interactivos, con `gap: 2rem`), y un círculo de 24px centrado en cada thumb no solapa ningún otro objetivo interactivo.
Observación: aunque el criterio se cumple por espaciado, aumentar el thumb a 24x24px mejoraría la usabilidad táctil.
Ubicación: `modulo_gestos/demo/mapa.html:39-40`; `fase5/style.css:93-105`; `fase_evaluacion/style.css:207-214`.

---

### 3.3 Principio 3: Comprensible

La información y el manejo de la interfaz deben ser comprensibles.

#### Pauta 3.1 Legible

##### 3.1.1 Idioma de la página (Nivel A) -- No conforme

Barrera: la interfaz del alumno (Gradio) se sirve con `lang="en"` porque la plantilla de Gradio 6.33.0 declara `<html lang="en">` y el código de `student_app.py` no lo sobreescribe (ni en `head=`, ni en `STUDENT_JS`, ni en `demo.load`). Verificado en ejecución: el DOM renderizado muestra `<html lang="en">`. El contenido está íntegramente en español, por lo que un lector de pantalla usará fonética inglesa para leerlo. Las demás páginas (4 de `web/`, `modulo_pizarra`, 21 de `modulo_gestos`) declaran `lang="es"` correctamente.
Severidad: Menor.
Frecuencia: 1 página (interfaz del alumno).
Ubicación: plantilla de Gradio (`gradio/templates/frontend/index.html:3`); `src/cognitive_agent/adapters/inbound/gradio/student_app.py` (sin override).
Posible remediación: fijar `document.documentElement.lang = 'es'` en `STUDENT_JS` o inyectar `<html lang="es">` vía el parámetro `head=` de Gradio.

##### 3.1.2 Idioma de las partes (Nivel AA) -- No conforme

Barrera: en `modulo_gestos/`, hay etiquetas y textos de interfaz en inglés sin marcar con `lang="en"`; ninguna página del módulo usa ese atributo. El criterio exime los términos técnicos y las palabras integradas en el idioma, lo que cubre buena parte de los casos ("pointing", "grounding", "dwell", "ground truth", "few-shot", "backend", "frames"). Quedan fuera de la excepción las etiquetas en inglés corriente que un lector de pantalla pronunciará con fonética española: "Full", "Partial", "Fallback", "lost", "Timeline de detección", "Dwell threshold", "+1 Frame".
Severidad: Menor.
Frecuencia: unas 15 etiquetas en 5 páginas.
Ubicación: `modulo_gestos/fase3/index.html:76-78`; `fase3/evaluacion.html:79`, `109-111` y `115-121`; `fase_evaluacion/evaluacion_heuristica/index.html:151`, `181-183` y `187-193`; `fase_evaluacion/index.html:37`; `fase5/evaluacion.html:76`.
Evidencia:
```html
<!-- modulo_gestos/fase3/evaluacion.html:109-111 -->
<div class="legend-item"><span class="dot" style="background:#4DFF88"></span> Full</div>
<div class="legend-item"><span class="dot" style="background:#FFD700"></span> Partial</div>
<div class="legend-item"><span class="dot" style="background:#FF8C4D"></span> Fallback</div>
<!-- modulo_gestos/fase_evaluacion/index.html:37 -->
<label class="config-label">Dwell threshold</label>
```
Posible remediación: traducir las etiquetas que tengan equivalente ("Completo", "Parcial", "Umbral de permanencia") o envolverlas con `<span lang="en">...</span>`.

#### Pauta 3.2 Predecible

##### 3.2.1 Al recibir el foco (Nivel A) -- Conforme

Ningún componente produce un cambio de contexto al recibir el foco.

##### 3.2.2 Al recibir entradas (Nivel A) -- Conforme

Los cambios de contexto requieren acción explícita (botón, Enter). Los selectores de sesión en `control.js` actualizan la vista, pero no navegan a otra página.

##### 3.2.3 Navegación consistente (Nivel AA) -- Conforme

Las interfaces principales son aplicaciones de página única sin menús repetidos. En `modulo_gestos/`, 12 páginas comparten `<nav class="phase-nav">` o `<nav class="eval-nav">` con la misma estructura y orden relativo.

##### 3.2.4 Identificación consistente (Nivel AA) -- Conforme

Los botones y controles se identifican de forma consistente: "Activar/Desactivar cámara", "Calibrar/Recalibrar pizarra", "Dictar con micrófono/Detener dictado".

##### 3.2.6 Ayuda consistente (Nivel A, WCAG 2.2) -- No aplica

No existen mecanismos de ayuda recurrentes entre páginas (página de contacto, FAQ, chat de soporte, enlace de ayuda). Los atajos de teclado y los textos de estado no constituyen mecanismos de ayuda en el sentido que exige este criterio.

#### Pauta 3.3 Asistencia para la entrada de datos

##### 3.3.1 Identificación de errores (Nivel A) -- Conforme

Los errores se identifican con texto descriptivo: "Permiso de cámara denegado", "No se pudo abrir la cámara", "Sin conexión con la aplicación del profesor. Reintentando..." Los mensajes de error usan `role="alert"` (assertive) en la interfaz del profesor (`web/index.html:406`) y `aria-live="assertive"` en `modulo_pizarra`. Nota: `<p id="conexion">` en `alertas.html:78` carece de `role` o `aria-live` (ver 4.1.3).

##### 3.3.2 Etiquetas o instrucciones (Nivel A) -- No conforme

Barrera: en `modulo_gestos/`, 6 controles no tienen ninguna etiqueta ni instrucción, ni visible ni programática: las barras de posición `seekBar` y los selectores de velocidad `speedSelect` de tres páginas. `txt-raw` tiene `<label class="field-label">Respuesta VLLM</label>` encima (`comparar_vllm/index.html:95`) y `txt-prompt` tiene `<h3>Prompt</h3>` (`comparar_vllm/index.html:115`), ambos sin asociación programática (ver 1.3.1). Otros 25 campos tienen etiqueta visible, pero sin asociación programática; ese defecto se documenta en 1.3.1, instancia 2.
Severidad: Mayor.
Frecuencia: 6 controles en 3 páginas.
Ubicación: `modulo_gestos/fase3/evaluacion.html:71` y `73`; `fase4/evaluacion.html:75` y `77`; `fase_evaluacion/evaluacion_heuristica/index.html:143` y `145`; `fase_evaluacion/comparar_vllm/index.html:102` y `118`.
Evidencia:
```html
<!-- modulo_gestos/fase4/evaluacion.html:74-77 -->
<button id="playBtn"   class="btn btn-primary">▶ Play</button>
<input  id="seekBar"   type="range" min="0" max="1000" value="0" class="seek-bar" />
<span   id="timeDisplay" class="time-display">0:00 / 0:00</span>
<select id="speedSelect" class="speed-select">
<!-- modulo_gestos/fase_evaluacion/comparar_vllm/index.html:118 -->
<textarea id="txt-prompt" rows="9"></textarea>
```
Posible remediación: añadir `<label for="...">` visible o, como mínimo, `aria-label` ("Posición del vídeo", "Velocidad de reproducción", "Prompt") a cada control.

##### 3.3.3 Sugerencias ante errores (Nivel AA) -- Conforme

Los mensajes de error proporcionan sugerencias cuando es posible: "Abre la página en localhost o mediante HTTPS para usar la cámara", "Conecta la cámara USB o selecciónala en la lista".

##### 3.3.4 Prevención de errores (legal, financiero, datos) (Nivel AA) -- No aplica

La aplicación no procesa datos legales, financieros ni sometidos a verificación.

##### 3.3.7 Entrada redundante (Nivel A, WCAG 2.2) -- Conforme

No se solicita al usuario introducir la misma información más de una vez en un mismo proceso.

##### 3.3.8 Autenticación accesible (mínimo) (Nivel AA, WCAG 2.2) -- No aplica

La aplicación no requiere autenticación de usuario.

---

### 3.4 Principio 4: Robusto

El contenido debe ser suficientemente robusto para ser interpretado por una amplia variedad de agentes de usuario, incluidas las tecnologías de asistencia.

#### Pauta 4.1 Compatible

##### 4.1.2 Nombre, función, valor (Nivel A) -- No conforme

Este criterio presenta 2 incumplimientos diferenciados.

*Instancia 1 -- Estados y roles no expuestos en modulo_gestos*
Barrera: en las 21 páginas de `modulo_gestos/` y en su JavaScript no se usa ningún atributo ARIA. Los grupos de botones de etiqueta son `<button>` nativos, con nombre y rol correctos, pero su estado seleccionado solo se marca con la clase CSS `active`: falta `aria-pressed` (o un patrón `radiogroup` con `aria-checked`). Los controles personalizados no exponen rol: las zonas de carga (`<section id="dropZone">` con listener `click`) y los chips reordenables (`<div class="region-chip" draggable>`).
Severidad: Mayor.
Frecuencia: grupos de botones de etiqueta en 5 páginas; 8 zonas de carga; 1 lista de chips.
Ubicación: `modulo_gestos/fase2/index.html:23-35`; `fase3/index.html:35-36` y `40-41`; `fase3/evaluacion.html:32-44`; `fase4/evaluacion.html:28-35`; `fase_evaluacion/evaluacion_heuristica/index.html:104-116`; estado gestionado en `fase3/main.js:128` y `138`, `fase2/main.js:119`, `fase4/evaluacion_main.js:192` y `199`. Zonas de carga: ver 2.1.1.
Evidencia:
```html
<!-- modulo_gestos/fase3/index.html:34-36 -->
<span class="condition-label">Movimiento</span>
<button class="tag active" data-group="movement" data-value="lento">Lento</button>
<button class="tag"        data-group="movement" data-value="rapido">Rápido</button>
```
```javascript
// modulo_gestos/fase3/main.js:128: el estado solo cambia la clase
.forEach(b => b.classList.toggle('active', b === btn));
```
Posible remediación: sincronizar `aria-pressed="true|false"` con la clase `active` en cada botón, agrupar cada conjunto con `role="group"` y `aria-label`, y dar `role="button"` a las zonas de carga o sustituirlas por `<button>`.

*Observación -- Patrón label+role=button en modulo_pizarra*
Los botones de subir archivo usan `<label role="button" tabindex="0">` en vez de un `<button>` real. El patrón funciona (nombre, rol y activación con Enter y Espacio vía `pizarra.js:634-635`), pero es no estándar y puede confundir a algunas tecnologías de asistencia. No se cuenta como incumplimiento porque el nombre, función y valor están expuestos correctamente.
Severidad: (observación).
Frecuencia: 2 elementos.
Ubicación: `modulo_pizarra/static/index.html:76-77`
Evidencia:
```html
<label class="file-button" role="button" tabindex="0">
  Subir foto<input id="photo-input" type="file" accept="image/*">
</label>
```
Posible remediación: sustituir por `<button type="button" onclick="document.getElementById('photo-input').click()">Subir foto</button>` con el input file oculto.

*Observación sobre el landmark `contentinfo` en la interfaz del alumno (Gradio)*: verificado en ejecución, la página renderizada tiene `main` y `banner` pero no `<footer>` ni `role="contentinfo"`. Ningún criterio WCAG exige ese landmark y su ausencia no afecta al nombre, función o valor de ningún componente, por lo que no se cuenta como incumplimiento de 4.1.2. Añadirlo es una mejora opcional solo si existe contenido de pie de página que mostrar.

Nota: la interfaz del alumno (Gradio), verificada en ejecución, cumple parcialmente con los nombres, roles y valores de sus controles nativos. Los botones tienen nombre accesible, el botón de ajustes tiene `aria-expanded` y `aria-controls`, y el accordion funciona correctamente. Sin embargo, los `<textarea>` tienen un conflicto: cada uno lleva `aria-label` descriptivo ("Aclaración", "Notas") pero también un `<span class="sr-only">Textbox</span>` generado por Gradio dentro de su `<label>`, lo que produce anuncios redundantes y confusos en lectores de pantalla (ver 1.3.1, instancia 4). Además, los 15 status-trackers de Gradio carecen de `aria-hidden` y anuncian "0.0s" intermitentemente (ver 4.1.3, instancia 2).

##### 4.1.3 Mensajes de estado (Nivel AA) -- No conforme

Este criterio presenta 3 incumplimientos diferenciados.

*Instancia 1 -- Sin aria-live en modulo_gestos*
Barrera: en `modulo_gestos/`, las actualizaciones dinámicas de estado (mensaje de estado, insignias de calibración, detección y gesto, contador de FPS) se escriben en el DOM con `textContent` sobre elementos sin `role="status"` ni `aria-live`. Las personas que usan lector de pantalla no perciben estos cambios.
Severidad: Mayor.
Frecuencia: de 3 a 5 elementos dinámicos por página en las páginas con cámara o vídeo (demos, fases, captura y protocolo).
Ubicación: `modulo_gestos/demo/panel.html:166` y `179-183` (actualizados en `demo/panel.js:249-285`); `demo/mapa.html:87` y `100-104` (`demo/mapa.js:238-270`); `fase_evaluacion/protocolo.html:26-30`; `fase_evaluacion/captura.html:38-40` (`fase_evaluacion/captura_main.js:230`, `342` y `346`).
Evidencia:
```html
<!-- modulo_gestos/demo/panel.html:166 y 180-182 -->
<p id="status" class="status">Cargando modelos…</p>
<div id="calibBadge"    class="badge badge-warn">Sin calibrar</div>
<div id="trackingBadge" class="badge badge-off">Sin detección</div>
<div id="pointingBadge" class="badge badge-off">Sin gesto</div>
```
```javascript
// modulo_gestos/demo/panel.js:258 y 285
this.pointingBadge.textContent = 'Sin gesto';
this.statusEl.textContent = msg;
// Sin role="status" ni aria-live: el lector no anuncia el cambio
```
Posible remediación: añadir `role="status"` y `aria-live="polite"` a los contenedores de estado, y `aria-live="assertive"` para errores. No marcar como región viva el contador de FPS.

*Instancia 2 -- Mensajes de estado sin aria-live en las interfaces principales*
Barrera: varios elementos reciben actualizaciones de estado vía `textContent` pero carecen de `role` y `aria-live`:
- `<p id="conexion">` (`alertas.html:78`): "Sin conexión... Reintentando..."
- `#auto-status` (`web/index.html:541`): "Voz detectada...", "Frase enviada, transcribiendo...", "Error al enviar el audio" (L876-878, L1002, L1034).
- `#conn-label` (`web/index.html:587`): "reconectando", "abierto en otra pestaña" (L1266, L1583).
- `#gesture-camera-status` (`web/index.html:568`): errores de cámara (`web/gestures.js:220`).
- `#pointer-status` y `#server-info` (`modulo_pizarra/static/index.html:95` y `:68`; `pizarra.js:299`, `:673`).
Severidad: Menor.
Frecuencia: 6 elementos en 3 páginas.
Posible remediación: añadir `role="status"` y `aria-live="polite"` a cada elemento.

*Instancia 3 -- Status-trackers de Gradio anuncian "0.0s" al lector de pantalla*
Barrera: verificado en ejecución con lector de pantalla. La interfaz del alumno contiene 15 elementos `[data-testid="status-tracker"]` generados por Gradio. La clase `.hide` de Gradio solo aplica `opacity: 0; pointer-events: none`, sin `aria-hidden="true"` ni `display: none`. Estos elementos permanecen en el árbol de accesibilidad. El componente `gr.Timer(1.0)` dispara cada segundo, y Gradio rellena brevemente los status-trackers con el tiempo de procesamiento (p. ej., "0.0s"). El lector de pantalla anuncia este contenido de forma intermitente e inesperada al interactuar con la página, especialmente alrededor de los campos de texto.
Severidad: Mayor.
Frecuencia: 15 elementos, disparados cada segundo.
Ubicación: `src/cognitive_agent/adapters/inbound/gradio/student_app.py` (componentes Gradio y `gr.Timer(1.0)` en línea 1765)
Evidencia (DOM renderizado):
```html
<!-- 15 status-trackers con display:flex + opacity:0, sin aria-hidden -->
<div data-testid="status-tracker" class="wrap center full svelte-1uj8rng hide"
     style="position: absolute; padding: 0px;">
  <!-- Gradio inyecta brevemente contenido como "0.0s" aqui -->
</div>
```
Posible remediación: inyectar `aria-hidden="true"` en los status-trackers vía JavaScript después del renderizado de Gradio, o aplicar `display: none` en vez de `opacity: 0` en la clase `.hide`. Alternativa: añadir CSS personalizado `.wrap.hide { display: none !important; }` en el bloque `css=` de student_app.py.

---

## 4. Resumen de hallazgos por severidad

### Críticos (impiden el acceso)

| # | Criterio | Descripción | Frecuencia | Componente |
|---|----------|-------------|-----------|------------|
| 1 | 1.4.3 | Contraste de texto inferior a 4.5:1 (ratios de 1.49:1 a 3.29:1 en modulo_gestos; opacidad en alertas.html) | 20+ selectores CSS + 2 reglas de opacidad | modulo_gestos, alertas.html |
| 2 | 2.1.1 | Funciones solo operables con ratón (zonas de carga, calibración sobre canvas, reordenación de chips, puntero sobre diapositiva) | 8 zonas de carga, calibración, 1 lista | modulo_gestos, index.html, modulo_pizarra |

### Mayores (dificultan significativamente el uso)

| # | Criterio | Descripción | Frecuencia | Componente |
|---|----------|-------------|-----------|------------|
| 1 | 1.1.1 | Canvas sin alternativa textual; imágenes few-shot sin alt | 39 canvas + imágenes dinámicas | modulo_pizarra, modulo_gestos |
| 2 | 1.3.1 | Labels no programáticos (span, label sin `for` o sin etiqueta) | 30+ campos en 11 páginas | modulo_gestos |
| 3 | 1.4.1 | Líneas temporales en canvas codificadas solo por color | 6 líneas temporales en 5 páginas | modulo_gestos |
| 4 | 1.4.11 | Bordes de inputs con ratio inferior a 3:1 | 11 selectores | modulo_gestos, index.html, student_app, control, modulo_pizarra |
| 5 | 1.4.10 | Scroll horizontal a 320 px en interfaz del profesor | 4 elementos | index.html |
| 6 | 2.1.4 | Atajo de un solo carácter (F) sin desactivar | 1 atajo | proyeccion.html |
| 7 | 2.4.7 | Foco invisible (`outline: none` sin sustituto en sliders y select; foco insuficiente en botones de modo) | 10 instancias + 2 botones | modulo_gestos, index.html |
| 8 | 3.3.2 | Controles sin etiqueta ni instrucción | 6 controles | modulo_gestos |
| 9 | 4.1.2 | Sin atributos ARIA; botones de etiqueta sin `aria-pressed`, zonas de carga sin rol | 21 páginas | modulo_gestos |
| 10 | 4.1.3 | Actualizaciones dinámicas sin `aria-live`; status-trackers anuncian "0.0s" al lector; 6 elementos de estado sin aria-live en interfaces principales | 3-5 por página + 15 trackers + 6 | modulo_gestos, student_app.py, index.html, alertas.html, modulo_pizarra |

### Menores (causan molestia)

| # | Criterio | Descripción | Frecuencia | Componente |
|---|----------|-------------|-----------|------------|
| 1 | 1.3.1 | Landmarks incompletos (sin `<main>`) | 7 de 21 páginas | modulo_gestos |
| 2 | 2.5.7 | Reordenación de regiones solo por arrastre | 1 interacción | modulo_gestos/fase_evaluacion |
| 3 | 1.3.1 | Section sin nombre accesible; labels sr-only duplicados | 3 secciones + 2 labels | student_app.py, index.html |
| 4 | 2.4.5 | Sin segunda vía de acceso a páginas del profesor y de modulo_gestos | 2 + 9 páginas | index.html, modulo_gestos |
| 5 | 3.1.1 | Interfaz del alumno servida con `lang="en"` (contenido en español) | 1 página | student_app.py |
| 6 | 3.1.2 | Etiquetas en inglés sin `lang="en"` | 15 etiquetas aprox. | modulo_gestos |
| 7 | 2.2.1 | Banner de errores que se borra a los 12 segundos | 1 mecanismo | index.html |

---

## 5. Hoja de ruta de remediación

### Prioridad alta (resolver en 1-2 semanas)

| Acción | Criterios afectados | Esfuerzo estimado | Impacto |
|--------|---------------------|-------------------|---------|
| Inyectar `aria-hidden="true"` en status-trackers y spans "Textbox" sr-only vía JS post-renderizado | 1.3.1, 4.1.3 | Bajo | Elimina anuncios "0.0s" y "Textbox" espurios en lectores de pantalla |
| Corregir colores de texto en modulo_gestos y opacidad en alertas.html para alcanzar 4.5:1 | 1.4.3 | Bajo | Texto legible para personas con baja vision |
| Hacer operables por teclado las zonas de carga, calibración, puntero y orden de regiones en modulo_gestos, profesor y modulo_pizarra | 2.1.1 | Alto | Permite a personas que usan teclado operar todos los controles |

### Prioridad media (resolver en 1-3 meses)

| Acción | Criterios afectados | Esfuerzo estimado | Impacto |
|--------|---------------------|-------------------|---------|
| Añadir `<main>` en las 7 páginas de modulo_gestos que carecen de él | 1.3.1 | Bajo | Navegación por regiones para AT |
| Fijar `document.documentElement.lang = 'es'` en la interfaz del alumno | 3.1.1 | Bajo | Fonética correcta en lectores de pantalla |
| Añadir `role="status"` y `aria-live="polite"` a los 6 elementos de estado en alertas.html, index.html y modulo_pizarra | 4.1.3 | Bajo | Cambios de estado anunciados al lector |
| Corregir reflujo en index.html: `max-width: 100%` y unidades relativas | 1.4.10 | Bajo | Elimina scroll horizontal a 320 px |
| Sustituir `outline: none` por `:focus-visible` con alto contraste | 2.4.7 | Bajo | Foco visible para navegación por teclado |
| Añadir `aria-live` a contenedores de estado dinámico | 4.1.3 | Medio | Anuncios de cambios de estado para AT |
| Añadir `aria-label` a canvas, `aria-pressed` a botones de etiqueta y rol a zonas de carga | 1.1.1, 4.1.2 | Medio | Nombre, rol y valor para AT |
| Asociar etiquetas con `<label for="...">` o `aria-label` en formularios de modulo_gestos | 1.3.1, 3.3.2 | Bajo | Asociación programática campo-etiqueta |
| Mantener los mensajes de error de index.html hasta que se cierren, sin temporizador | 2.2.1 | Bajo | Tiempo suficiente para leer los errores |
| Elevar color de bordes de inputs a ratio 3:1 | 1.4.11 | Bajo | Componentes perceptibles para baja visión |

### Prioridad baja (mejora continua)

| Acción | Criterios afectados | Esfuerzo estimado | Impacto |
|--------|---------------------|-------------------|---------|
| Añadir patrón o tabla de tramos a las líneas temporales | 1.4.1 | Medio | No depender solo del color |
| Marcar términos en inglés con `lang="en"` | 3.1.2 | Bajo | Pronunciación correcta en AT |
| Aumentar thumbs de sliders a 24x24px (recomendación; el criterio se cumple por espaciado) | 2.5.8 | Bajo | Mejora la usabilidad táctil |
| Añadir botones "Subir" y "Bajar" a los chips de región | 2.5.7 | Bajo | Operable sin motricidad fina |
| Condicionar atajo F a foco o añadir modificador | 2.1.4 | Bajo | Evita activación accidental |
| Asignar alternativas Alt+Shift a F7 y F2 y hacer visibles sus botones | Nota de 2.1.4 (recomendación) | Bajo | Atajos compatibles con AT |
| Añadir `aria-label` a section.history | 1.3.1 | Bajo | Nombre accesible para regiones |
| Eliminar `!important` de `letter-spacing` y `line-height` en student_app.py | 1.4.12 | Bajo | Permite ajustar el espaciado de texto |
| Diferenciar los títulos de profesor y alumno | Observación de 2.4.2 (recomendación) | Bajo | Distinguir las dos interfaces por su título |
| Sustituir label+role=button por `<button>` real (observación) | 4.1.2 | Bajo | Patrón nativo más robusto |

---

## 6. Lista completa de criterios evaluados

| Criterio | Nombre | Nivel | Estado | Notas |
|----------|--------|-------|--------|-------|
| 1.1.1 | Contenido no textual | A | No conforme | Canvas sin alternativa en modulo_pizarra y modulo_gestos |
| 1.2.1 | Solo audio y solo vídeo | A | No aplica | Sin contenido pregrabado |
| 1.2.2 | Subtítulos (pregrabado) | A | No aplica | Sin vídeo pregrabado con audio |
| 1.2.3 | Audiodescripción o alternativa | A | No aplica | Sin vídeo pregrabado |
| 1.2.4 | Subtítulos (en directo) | AA | No aplica | Flujos de cámara sin audio informativo |
| 1.2.5 | Audiodescripción (pregrabado) | AA | No aplica | Sin vídeo pregrabado |
| 1.3.1 | Información y relaciones | A | No conforme | Labels no programáticos y páginas sin main en modulo_gestos; labels "Textbox" y section sin nombre en alumno y profesor |
| 1.3.2 | Secuencia significativa | A | Conforme | Orden DOM = orden visual |
| 1.3.3 | Características sensoriales | A | Conforme | Instrucciones textuales y visuales |
| 1.3.4 | Orientación | AA | Conforme | Sin restricción de orientación |
| 1.3.5 | Identificar propósito del campo | AA | No aplica | Sin campos de datos personales de la lista de propósitos |
| 1.4.1 | Uso del color | A | No conforme | Líneas temporales solo por color en modulo_gestos |
| 1.4.2 | Control del audio | A | Conforme | Audio bajo control del usuario |
| 1.4.3 | Contraste (mínimo) | AA | No conforme | Más de 20 selectores en modulo_gestos y opacidad en alertas.html por debajo de 4.5:1 |
| 1.4.4 | Cambio de tamaño del texto | AA | Conforme | Zoom de página al 200% funciona (observación: !important bloquea zoom solo-de-texto) |
| 1.4.5 | Imágenes de texto | AA | Conforme | Sin imágenes de texto |
| 1.4.10 | Reflujo | AA | No conforme | Profesor: scroll horizontal a 320px. Solo profesor y alumno medidos en ejecución |
| 1.4.11 | Contraste no textual | AA | No conforme | Bordes de inputs con ratios de 1.28:1 a 1.35:1 en modulo_gestos y hasta 2.56:1 en el resto |
| 1.4.12 | Espaciado de texto | AA | Conforme | Sin pérdida de contenido al ajustar espaciado; !important en 2 reglas (observación) |
| 1.4.13 | Contenido en hover/foco | AA | Conforme | Panel cerrable con Escape |
| 2.1.1 | Teclado | A | No conforme | Carga de archivos, calibración, puntero y reordenación solo con ratón en modulo_gestos, profesor y modulo_pizarra |
| 2.1.2 | Sin trampa de teclado | A | Conforme | Sin trampas encontradas |
| 2.1.4 | Atajos de un solo carácter | A | No conforme | Tecla F sin desactivar en proyeccion.html |
| 2.2.1 | Tiempo ajustable | A | No conforme | Banner de errores del profesor se borra a los 12 s |
| 2.2.2 | Pausar, detener, ocultar | A | Conforme | Respeta prefers-reduced-motion |
| 2.3.1 | Tres destellos o menos | A | Conforme | Animaciones por debajo del umbral |
| 2.4.1 | Saltar bloques | A | Conforme | Páginas sin mecanismo carecen de bloques repetidos |
| 2.4.2 | Titulado de páginas | A | Conforme | Todas con title; profesor y alumno comparten "Cognitive Agent" (observación) |
| 2.4.3 | Orden del foco | A | Conforme | Orden lógico del foco |
| 2.4.4 | Propósito de enlaces (contexto) | A | Conforme | Enlaces con texto descriptivo |
| 2.4.5 | Múltiples vías | AA | No conforme | Sin segunda vía de acceso a páginas del profesor y modulo_gestos |
| 2.4.6 | Encabezados y etiquetas | AA | Conforme | Encabezados descriptivos |
| 2.4.7 | Foco visible | AA | No conforme | outline: none sin sustituto en modulo_gestos e index.html |
| 2.4.11 | Foco no oscurecido (mínimo) | AA | Conforme | position:fixed en proyeccion.html sin controles interactivos; sin oscurecimiento |
| 2.5.1 | Gestos del puntero | A | Conforme | Solo clics de un punto |
| 2.5.2 | Cancelación del puntero | A | Conforme | Eventos en clic, no mousedown |
| 2.5.3 | Etiqueta en el nombre | A | Conforme | Labels coinciden con nombres accesibles |
| 2.5.4 | Actuación por movimiento | A | Conforme | Gestos por cámara en modulo_gestos: excepción de esencialidad |
| 2.5.7 | Movimientos de arrastre | AA | No conforme | Reordenación de regiones solo por arrastre |
| 2.5.8 | Tamaño del objetivo (mínimo) | AA | Conforme | Sliders de 13-14px cumplen por excepción de espaciado |
| 3.1.1 | Idioma de la página | A | No conforme | Interfaz del alumno (Gradio) servida con lang="en" |
| 3.1.2 | Idioma de las partes | AA | No conforme | Etiquetas en inglés no técnico sin lang="en" |
| 3.2.1 | Al recibir el foco | A | Conforme | Sin cambios de contexto al recibir foco |
| 3.2.2 | Al recibir entrada | A | Conforme | Cambios requieren acción explícita |
| 3.2.3 | Navegación consistente | AA | Conforme | Sin menús repetidos entre páginas; cabeceras de modulo_gestos consistentes |
| 3.2.4 | Identificación consistente | AA | Conforme | Nomenclatura consistente |
| 3.2.6 | Ayuda consistente | A | No aplica | Sin mecanismos de ayuda recurrentes |
| 3.3.1 | Identificación de errores | A | Conforme | Errores con texto descriptivo |
| 3.3.2 | Etiquetas o instrucciones | A | No conforme | 6 controles sin etiqueta en modulo_gestos |
| 3.3.3 | Sugerencia ante errores | AA | Conforme | Mensajes con acción sugerida |
| 3.3.4 | Prevención de errores | AA | No aplica | Sin datos legales/financieros |
| 3.3.7 | Entrada redundante | A | Conforme | Sin entrada redundante |
| 3.3.8 | Autenticación accesible | AA | No aplica | Sin autenticación |
| 4.1.2 | Nombre, función, valor | A | No conforme | Sin ARIA ni aria-pressed en modulo_gestos |
| 4.1.3 | Mensajes de estado | AA | No conforme | Sin aria-live en modulo_gestos, interfaces principales y modulo_pizarra; status-trackers "0.0s" en alumno |

**Leyenda**: Conforme = cumple el criterio - No conforme = incumple el criterio - No aplica = criterio no aplicable al contenido

---

Las interfaces principales del profesor y del alumno demuestran un trabajo deliberado en accesibilidad: skip link, landmarks semánticos, `aria-live`, `role="log"`, `role="progressbar"`, accordion ARIA, `aria-pressed`, `:focus-visible` con 3 px, `.sr-only`, SpeechSynthesis con `lang="es-ES"`, `prefers-reduced-motion` en las páginas secundarias (`alertas.html`, `proyeccion.html`) y configuración centralizada de atajos y politeness en `config/default.yaml`. Los incumplimientos se concentran en `modulo_gestos/`, desarrollado como investigación del TFM con prioridades distintas a la conformidad WCAG.