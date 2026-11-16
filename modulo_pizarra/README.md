# Módulo de pizarra

Banco de pruebas independiente para clases sin PDF. Cuando se detecta una expresión
deíctica y la pizarra está calibrada, se captura la pizarra y se envía a Gemini junto
con el punto al que apunta el profesor, para generar la aclaración al alumno ciego.

Reutiliza sin copiarlos los componentes del agente: las reglas de deixis y el
clasificador JEV/Nimble, el validador de aclaraciones, el adaptador de Gemini y el
JavaScript de gestos y calibración (`src/cognitive_agent/adapters/inbound/web`).

## Ejecución

Con el mismo entorno y las mismas credenciales de Google Cloud que el agente:

```powershell
python modulo_pizarra/app.py
```

Abre `http://127.0.0.1:7870` en Chrome o Edge. Opciones:

- `--modelo gemini-2.5-flash`: cambia el modelo (por defecto, `llm.clarification_model`).
- `--solo-reglas`: detecta la deixis solo con reglas, sin JEV ni Nimble.
- `--port 7870`.

## Uso

1. Elige una fuente: **Cámara en vivo**, **Subir foto** o **Subir vídeo**.
2. Pulsa **Calibrar pizarra** y haz clic en las cuatro esquinas de la pizarra:
   superior izquierda, superior derecha, inferior derecha e inferior izquierda.
   La calibración se guarda por fuente y resolución.
3. Escribe la frase del profesor y pulsa **Detectar y aclarar** (o Enter). Con
   **Dictar con micrófono**, cada frase reconocida se envía automáticamente.

El punto que se envía se elige en este orden:

1. **Punto manual** (**Marcar punto a mano**): se envía como posición fiable.
2. **Gesto** detectado por MediaPipe en los últimos 4 segundos (en vídeo, en tiempo
   del vídeo): se envía como posición aproximada, junto con el fotograma en el que se
   detectó, no el del momento de enviar.
3. **Ninguno**: Gemini localiza el referente solo a partir de la frase.

En las fotos el gesto se evalúa con un único fotograma, sin la histéresis temporal
del vídeo. Si no se detecta, se puede marcar el punto a mano.

## Qué recibe Gemini

- La pizarra **rectificada** con una homografía (vista de frente) y con un aro rojo en
  el punto señalado.
- Una **ampliación** de la zona señalada, para leer mejor lo escrito a mano.
- La frase, la expresión detectada, el contexto, la asignatura y la posición en texto
  («la zona inferior derecha de la pizarra», con sus coordenadas normalizadas).

El prompt está en `prompts/aclaracion_pizarra.v1.md`. Es una adaptación de
`clarification.v3` que prohíbe mencionar el aro y obliga a decir que algo no se lee
en lugar de inventarlo. La respuesta pasa por el mismo `ClarificationValidator` que
el agente.

Si las reglas no encuentran deixis, o el clasificador la descarta, no se llama a
Gemini. **Forzar aunque no haya deixis** omite esa comprobación para hacer pruebas.

## Integración en el agente

`pizarra.py` no depende de la interfaz web:

- `whiteboard_applies(pdf_loaded=..., calibrated=...)` concentra la condición de uso.
- `WhiteboardClarifier.clarify(frame=..., corners=..., utterance=..., pointer=...)` hace
  la detección, la rectificación y la llamada a Gemini.

Para integrarlo, la vista del profesor tendría que enviar el fotograma y las esquinas
de la calibración, igual que ahora envía el punto del gesto.

## Tests

```powershell
python -m pytest tests/test_modulo_pizarra.py
```
