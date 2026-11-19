---
name: student_question
version: v1
role: user
placeholders: [SUBJECT, SOURCE, QUESTION, HISTORY, SPEAKER_UTTERANCE, RECENT_CONTEXT, POINTER, SLIDE_DESCRIPTION, IMAGES]
---
Asignatura:
{SUBJECT}

Qué se está mostrando:
{SOURCE}

>>> PREGUNTA DEL ALUMNO (lo que tienes que responder) <<<
{QUESTION}

Preguntas anteriores del alumno en esta clase (de la más antigua a la más reciente):
{HISTORY}

Lo último que ha dicho el profesor:
{SPEAKER_UTTERANCE}

Contexto reciente de la explicación:
{RECENT_CONTEXT}

Punto señalado por el profesor:
{POINTER}

Descripción accesible de la diapositiva:
{SLIDE_DESCRIPTION}

Imágenes adjuntas:
{IMAGES}
