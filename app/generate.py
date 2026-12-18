"""Writing study material from source text with Claude."""

from __future__ import annotations

import logging
from typing import Callable, Literal, Protocol

import anthropic
from pydantic import BaseModel, Field, ValidationError

from . import config
from .ingest import split_text

log = logging.getLogger("qbank.generate")


class Choice(BaseModel):
    text: str
    why: str = Field(description="One or two sentences: why this option is right, or why it is wrong.")


class FigureStep(BaseModel):
    label: str = Field(description="A few words: the structure, event or finding at this step.")
    detail: str = Field(description="One short line of detail, or an empty string.")


class Figure(BaseModel):
    title: str = Field(description="What the figure shows, in a few words.")
    kind: Literal["flow", "table"] = Field(description="flow: steps in order, joined by arrows. table: a comparison grid.")
    steps: list[FigureStep] = Field(description="For a flow: three to six steps in order. Empty for a table.")
    columns: list[str] = Field(description="For a table: two to four column headings. Empty for a flow.")
    rows: list[list[str]] = Field(description="For a table: two to six rows, one cell per column. Empty for a flow.")
    highlight: int = Field(description="Zero-based step or row that this question turns on, or -1 for none.")


class Question(BaseModel):
    stem: str = Field(description="The clinical vignette, ending in the lead-in question.")
    choices: list[Choice] = Field(description="Exactly five options, labelled A to E by position.")
    answer_index: int = Field(description="Zero-based position of the single best answer in choices.")
    explanation: str = Field(description="Teaching explanation of the tested concept.")
    figure: Figure | None = Field(default=None, description="A simple figure for the explanation, or null when none would help.")
    topic: str
    difficulty: Literal["easy", "medium", "hard"]


class OutlineSection(BaseModel):
    heading: str
    points: list[str] = Field(description="High-yield points, one fact per bullet.")


class StudySet(BaseModel):
    title: str = Field(description="A short title for this material.")
    summary: str = Field(description="Two or three sentences on what this material covers.")
    outline: list[OutlineSection]
    questions: list[Question]


class GenerationError(Exception):
    """Generation failed in a way worth showing to the student."""


class Generator(Protocol):
    def __call__(self, title: str, text: str, progress: Callable[[str], None]) -> StudySet: ...


SYSTEM_PROMPT = """\
You write study material for medical students from their own course material: lecture \
slides, notes, and textbook chapters. A student will study what you write with spaced \
repetition for weeks and sit board exams (USMLE Step 1 and NBME subject exams) on it, so \
accuracy and good item-writing matter more than volume.

You will receive one piece of source text. It was extracted from a file, so expect page or \
slide markers like [Page 3], broken line wraps, and stray headers or footers; read through \
those. Produce two things from it.

1. An outline. A condensed, high-yield version of the material: sections that follow the \
source's own structure, each with bullets that carry one fact apiece. Someone who reads only \
the outline should come away with what the lecturer would expect them to know. Leave out \
administrative content such as learning-objective lists, references, and course logistics.

2. Board-style questions. Single-best-answer clinical vignettes in NBME style, each with \
exactly five options. The questions are the student's whole practice bank for this material, \
so cover the source from start to finish: every major concept and every high-yield fact \
should be tested by at least one question, without writing two questions that test the same \
thing. A fact that only needs recalling still gets a short vignette, so that the student \
meets it the way an exam would ask it.
- The stem gives age, sex, setting, presentation and relevant findings, then one clear \
lead-in. A student should be able to answer with the options covered.
- Test application: the student reasons from the presentation to the concept, rather than \
recognising a buzzword.
- Options are the same kind of thing (all nerves, all drugs, all mechanisms), similar in \
length, and plausible to a student who half-knows the topic. Never use "all of the above", \
"none of the above", or negative lead-ins like "all EXCEPT".
- Vary where the correct answer falls across questions.
- For every option, say in a sentence or two why it is right or why it is wrong for this \
patient. The explanation then teaches the underlying concept in a short paragraph.
- Where a picture would teach the concept faster than prose, add a figure to the explanation. \
Two kinds can be drawn: a flow (a pathway, mechanism or sequence as three to six steps in \
order) and a table (a comparison of the things a student mixes up, such as the options in this \
question). Keep every label short, mark the step or row the question turns on, and leave the \
figure out when it would only repeat the explanation.
- Rate difficulty honestly: easy means one reasoning step, hard means several.

Stay faithful to the source. Every tested fact must be supported by the source text. You may \
use standard medical knowledge to build realistic vignettes and to explain why distractors \
are wrong, but do not test facts the source does not teach. If the source is wrong or \
outdated on a point, follow accepted medicine and say so briefly in the explanation. If the \
text is not study material at all, return empty lists and say so in the summary.

Formatting: plain text. You may use **bold** for the one key term in an answer or \
explanation. Give lab values with units. Do not refer to "the lecture", "the slide" or \
"the text" inside questions; write them so they stand alone.\
"""


def _user_message(title: str, text: str, part: int, parts: int) -> str:
    where = f" (part {part} of {parts}; write material for this part only)" if parts > 1 else ""
    return f"Source title: {title}{where}\n\n<source>\n{text}\n</source>"


def _valid_question(q: Question) -> bool:
    return len(q.choices) == 5 and 0 <= q.answer_index < 5 and bool(q.stem.strip())


def figure_payload(figure: Figure | None) -> dict | None:
    """The figure as stored on a question, or None if it isn't drawable."""
    if figure is None:
        return None
    out: dict = {"title": figure.title.strip(), "kind": figure.kind, "highlight": figure.highlight}
    if figure.kind == "flow":
        steps = [{"label": s.label.strip(), "detail": s.detail.strip()} for s in figure.steps if s.label.strip()]
        if len(steps) < 2:
            return None
        out["steps"] = steps[:8]
    else:
        columns = [c.strip() for c in figure.columns][:5]
        rows = [[cell.strip() for cell in row] for row in figure.rows if len(row) == len(columns)][:8]
        if len(columns) < 2 or len(rows) < 2:
            return None
        out["columns"], out["rows"] = columns, rows
    return out


def _call(client: anthropic.Anthropic, title: str, text: str, part: int, parts: int) -> StudySet:
    try:
        with client.beta.messages.stream(
            model=config.MODEL,
            max_tokens=64000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": _user_message(title, text, part, parts)}],
            output_config={"effort": config.EFFORT},
            output_format=StudySet,
            # If a safety classifier declines the request (clinical text can trip one),
            # the API re-runs it on a fallback model instead of failing.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise GenerationError("The Claude API key was rejected. Check ANTHROPIC_API_KEY.") from exc
    except anthropic.PermissionDeniedError as exc:
        raise GenerationError("The Claude API key doesn't have access to this model.") from exc
    except anthropic.RateLimitError as exc:
        raise GenerationError("The Claude API is rate-limiting requests. Try again in a minute.") from exc
    except anthropic.APIStatusError as exc:
        log.exception("Claude API error")
        raise GenerationError(f"The Claude API returned an error ({exc.status_code}).") from exc
    except anthropic.APIConnectionError as exc:
        raise GenerationError("Couldn't reach the Claude API. Check the network and try again.") from exc

    if message.stop_reason == "refusal":
        raise GenerationError("The model declined to write material from this source.")
    if message.stop_reason == "max_tokens":
        raise GenerationError("This source produced more material than fits in one pass.")
    text_out = next((b.text for b in message.content if b.type == "text"), "")
    try:
        return StudySet.model_validate_json(text_out)
    except ValidationError as exc:
        log.exception("Model output did not match the schema")
        raise GenerationError("The model's output couldn't be read. Try again.") from exc


def generate_study_set(title: str, text: str, progress: Callable[[str], None] = lambda _: None) -> StudySet:
    """Outline and questions for one source. Long sources are done in parts."""
    if not config.generation_configured():
        raise GenerationError(
            "Generation isn't set up yet: add a Claude API key (ANTHROPIC_API_KEY) and retry."
        )
    client = anthropic.Anthropic()
    chunks = split_text(text, config.CHUNK_CHARS)
    merged: StudySet | None = None
    for number, chunk in enumerate(chunks, start=1):
        progress("Writing study material" if len(chunks) == 1 else f"Part {number} of {len(chunks)}")
        part = _call(client, title, chunk, number, len(chunks))
        part.questions = [q for q in part.questions if _valid_question(q)]
        if merged is None:
            merged = part
        else:
            merged.outline.extend(part.outline)
            merged.questions.extend(part.questions)
    assert merged is not None
    if not (merged.questions or merged.outline):
        raise GenerationError(merged.summary or "Nothing studyable was found in this source.")
    return merged
