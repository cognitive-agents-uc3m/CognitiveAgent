from __future__ import annotations
from dataclasses import dataclass, field, replace
from datetime import datetime
from ..value_objects.content_source import ContentSource
from ..value_objects.identifiers import ClarificationId, NoteEntryId, SessionId, SlideIdentifier
from ..value_objects.tags import (
    DEFAULT_CLARIFICATION_TAG_TEMPLATE,
    DEFAULT_SLIDE_TAG_TEMPLATE,
    ClarificationTag,
    SlideTag,
)
from .note_entry import (
    ClarificationNoteEntry,
    NoteEntry,
    NoteEntryKind,
    SlideTagNoteEntry,
    TextNoteEntry,
)
@dataclass
class StudentNotes:
    session_id: SessionId
    entries: list[NoteEntry] = field(default_factory=list)
    slide_tag_template: str = DEFAULT_SLIDE_TAG_TEMPLATE
    clarification_tag_template: str = DEFAULT_CLARIFICATION_TAG_TEMPLATE
    _next_sequence: int = 0
    @property
    def is_empty(self) -> bool:
        return not any(e.render().strip() for e in self.entries)
    @property
    def has_student_content(self) -> bool:
        return any(
            isinstance(e, TextNoteEntry) and not e.is_blank for e in self.entries
        )
    @property
    def last_entry(self) -> NoteEntry | None:
        return self.entries[-1] if self.entries else None
    @property
    def current_slide(self) -> SlideIdentifier | None:
        for entry in reversed(self.entries):
            if isinstance(entry, SlideTagNoteEntry) and entry.slide is not None:
                return entry.slide
        return None
    def has_clarification(self, clarification_id: ClarificationId) -> bool:
        return any(
            isinstance(e, ClarificationNoteEntry) and not e.is_review
            and e.clarification_id == clarification_id
            for e in self.entries
        )
    def has_review(self, clarification_id: ClarificationId) -> bool:
        return any(
            isinstance(e, ClarificationNoteEntry) and e.is_review
            and e.clarification_id == clarification_id
            for e in self.entries
        )
    def insert_review(
        self,
        *,
        clarification_id: ClarificationId,
        slide: SlideIdentifier,
        text: str,
        at: datetime,
        whiteboard: bool = False,
        whiteboard_during_slides: bool = False,
    ) -> ClarificationNoteEntry | None:
        """Linea "[Revisar ...]" para que el alumno repase despues una aclaracion."""
        if whiteboard:
            plantilla = "[Revisar — Pizarra]"
        elif whiteboard_during_slides:
            plantilla = "[Revisar — Pizarra (diapositiva {number})]"
        else:
            plantilla = "[Revisar — Diapositiva {number}]"
        if self.has_review(clarification_id):
            return None
        entry = ClarificationNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=self._next_seq(),
            created_at=at,
            source=ContentSource.LLM,
            slide=slide,
            tag=ClarificationTag(
                slide=slide, text=text,
                template=plantilla,
            ),
            clarification_id=clarification_id,
        )
        self.entries.append(entry)
        return entry
    def text_entries(self) -> list[TextNoteEntry]:
        return [e for e in self.entries if isinstance(e, TextNoteEntry)]
    def system_entries(self) -> list[NoteEntry]:
        return [e for e in self.entries if e.kind is not NoteEntryKind.TEXT]
    def _next_seq(self) -> int:
        seq = self._next_sequence
        self._next_sequence += 1
        return seq
    def append_student_text(
        self, text: str, *, at: datetime, slide: SlideIdentifier | None = None
    ) -> TextNoteEntry:
        entry = TextNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=self._next_seq(),
            created_at=at,
            source=ContentSource.STUDENT,
            slide=slide if slide is not None else self.current_slide,
            text=text,
        )
        self.entries.append(entry)
        return entry
    def insert_slide_tag(
        self, slide: SlideIdentifier, *, at: datetime
    ) -> SlideTagNoteEntry | None:
        last_significant = next(
            (e for e in reversed(self.entries) if e.render().strip()), None
        )
        if (
            isinstance(last_significant, SlideTagNoteEntry)
            and last_significant.slide == slide
        ):
            return None
        entry = SlideTagNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=self._next_seq(),
            created_at=at,
            source=ContentSource.SYSTEM,
            slide=slide,
            tag=SlideTag(slide=slide, template=self.slide_tag_template),
        )
        self.entries.append(entry)
        return entry
    def insert_slide_tag_at_start(
        self, slide: SlideIdentifier, *, at: datetime
    ) -> SlideTagNoteEntry | None:
        if self.system_entries():
            return None
        entry = SlideTagNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=-1,
            created_at=at,
            source=ContentSource.SYSTEM,
            slide=slide,
            tag=SlideTag(slide=slide, template=self.slide_tag_template),
        )
        self.entries.insert(0, entry)
        self._renumber()
        return entry
    def _renumber(self) -> None:
        from dataclasses import replace as _replace
        self.entries = [_replace(e, sequence=i) for i, e in enumerate(self.entries)]
        self._next_sequence = len(self.entries)
    def clarification_template(self, whiteboard: bool = False) -> str:
        """Etiqueta de la aclaracion en los apuntes. whiteboard=True: salio de la foto de
        la pizarra mientras habia PDF -> "[Aclaración — Pizarra (diapositiva 4)]"."""
        plantilla = self.clarification_tag_template
        if whiteboard:
            return plantilla.replace("Diapositiva {number}", "Pizarra (diapositiva {number})")
        return plantilla
    def insert_clarification(
        self,
        *,
        clarification_id: ClarificationId,
        slide: SlideIdentifier,
        text: str,
        at: datetime,
        whiteboard: bool = False,
    ) -> ClarificationNoteEntry | None:
        if self.has_clarification(clarification_id):
            return None
        entry = ClarificationNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=self._next_seq(),
            created_at=at,
            source=ContentSource.LLM,
            slide=slide,
            tag=ClarificationTag(
                slide=slide, text=text, template=self.clarification_template(whiteboard)
            ),
            clarification_id=clarification_id,
        )
        self.entries.append(entry)
        return entry
    def insert_clarification_in_section(
        self,
        *,
        clarification_id: ClarificationId,
        slide: SlideIdentifier,
        text: str,
        at: datetime,
        generated_at: datetime | None = None,
        whiteboard: bool = False,
    ) -> ClarificationNoteEntry | None:
        """Aclaracion anterior: va al final de los apuntes de SU diapositiva, no al final.

        Si la diapositiva tiene varias secciones (el profesor volvio a ella), elige la que
        estaba abierta cuando se genero la aclaracion. Si no tiene ninguna, crea su marca
        [Diapositiva N] en orden, antes de la primera diapositiva posterior del mismo PDF."""
        if self.has_clarification(clarification_id):
            return None
        entry = ClarificationNoteEntry(
            entry_id=NoteEntryId.new(),
            sequence=0,
            created_at=at,
            source=ContentSource.LLM,
            slide=slide,
            tag=ClarificationTag(
                slide=slide, text=text, template=self.clarification_template(whiteboard)
            ),
            clarification_id=clarification_id,
        )
        secciones = [
            i for i, e in enumerate(self.entries)
            if isinstance(e, SlideTagNoteEntry) and e.slide == slide
        ]
        if secciones:
            elegida = secciones[0]
            if generated_at is not None:
                anteriores = [i for i in secciones if self.entries[i].created_at <= generated_at]
                if anteriores:
                    elegida = anteriores[-1]
            nuevas: list[NoteEntry] = [entry]
            posicion = self._fin_de_seccion(elegida)
        else:
            marca = SlideTagNoteEntry(
                entry_id=NoteEntryId.new(),
                sequence=0,
                created_at=at,
                source=ContentSource.SYSTEM,
                slide=slide,
                tag=SlideTag(slide=slide, template=self.slide_tag_template),
            )
            nuevas = [marca, entry]
            posicion = next(
                (i for i, e in enumerate(self.entries)
                 if isinstance(e, SlideTagNoteEntry) and e.slide is not None
                 and e.slide.deck_id == slide.deck_id and e.slide.index > slide.index),
                len(self.entries),
            )
        self.replace_entries([
            replace(e, sequence=i)
            for i, e in enumerate(self.entries[:posicion] + nuevas + self.entries[posicion:])
        ])
        return next(e for e in self.entries if e.entry_id == entry.entry_id)
    def _fin_de_seccion(self, indice_marca: int) -> int:
        for posicion in range(indice_marca + 1, len(self.entries)):
            if isinstance(self.entries[posicion], SlideTagNoteEntry):
                return posicion
        return len(self.entries)
    def replace_entries(self, entries: list[NoteEntry]) -> None:
        self.entries = list(entries)
        self._next_sequence = max((e.sequence for e in entries), default=-1) + 1
    def render_raw(self) -> str:
        parts: list[str] = []
        for entry in self.entries:
            block = entry.render()
            if entry.kind is NoteEntryKind.TEXT:
                if not block:
                    continue
                parts.append(block)
            else:
                if parts:
                    parts.append("")
                parts.append(block)
        return "\n".join(parts)
    def student_text_only(self) -> str:
        return "\n".join(e.text for e in self.text_entries() if e.text)
    def outline(self) -> list[tuple[int, str, str]]:
        return [
            (e.sequence, e.kind.value, e.accessible_label)
            for e in self.entries
            if e.kind is not NoteEntryKind.TEXT
        ]
    @staticmethod
    def empty(
        session_id: SessionId,
        *,
        slide_tag_template: str = DEFAULT_SLIDE_TAG_TEMPLATE,
        clarification_tag_template: str = DEFAULT_CLARIFICATION_TAG_TEMPLATE,
    ) -> "StudentNotes":
        return StudentNotes(
            session_id=session_id,
            slide_tag_template=slide_tag_template,
            clarification_tag_template=clarification_tag_template,
        )
