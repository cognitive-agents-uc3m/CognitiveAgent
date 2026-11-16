---
name: clarification
version: v3
role: user
placeholders: [DEICTIC_EXPRESSION, VISUAL_FOCUS, POINTED_ELEMENT, SPEAKER_UTTERANCE, SLIDE_DESCRIPTION, RECENT_CONTEXT, SLIDE_NUMBER, SLIDE_COUNT]
migrated_from: prompts/base/clarification.user.v2.md
notes: Conserva la estructura de datos de v2 para el prompt de sistema v3.
---
Diapositiva actual:
{SLIDE_NUMBER} de {SLIDE_COUNT}

>>> ELEMENTO APUNTADO POR EL PROFESOR (dato prioritario) <<<
{POINTED_ELEMENT}

Expresion deictica detectada:
{DEICTIC_EXPRESSION}

Foco visual detectado:
{VISUAL_FOCUS}

Frase del orador:
{SPEAKER_UTTERANCE}

Contexto reciente de la explicacion:
{RECENT_CONTEXT}

Descripcion accesible de la diapositiva:
{SLIDE_DESCRIPTION}