# QBank

A study app for medical students. Drop in a lecture, your notes or a textbook chapter and get:

- **Flashcards**, one fact each
- **Board-style questions** (USMLE/NBME-style vignettes, five options, an explanation for every option)
- **An outline** of the high-yield points

Everything goes into one daily review, scheduled with spaced repetition (FSRS, the scheduler modern Anki uses), so each item comes back just before you'd forget it.

## Run it

Requires Python 3.11+.

```bash
pip install -e ".[dev]"
```

```bash
uvicorn app.main:app_factory --factory --reload
```

Open http://127.0.0.1:8000 and create an account. A small hand-written sample course is added so you can try studying straight away.

### Turning on generation

Writing cards and questions from your material uses the Claude API. Either sign in with `ant auth login`, or copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. Without it the app still runs; uploads are saved and can be retried once a key is in place.

Other settings (all optional) are listed in `.env.example`.

## Tests

```bash
pytest
```

The tests use a stand-in generator, so they need no API key and make no network calls.

## How it fits together

| Path | What it does |
|---|---|
| `app/main.py` | Pages, JSON endpoints, and the background job that processes a source |
| `app/ingest.py` | Text from PDF, PowerPoint, Word and plain-text files; splitting long sources |
| `app/generate.py` | The Claude call and the prompt that writes the outline, cards and questions |
| `app/srs.py` | Scheduling and the daily queue (due items plus a capped number of new ones) |
| `app/models.py` | Tables: users, courses, sources, items, reviews |
| `app/sample.py` | The sample course new accounts start with |
| `app/templates`, `app/static` | Screens, styles and the three small scripts (study session, upload, globe) |

Data is stored in SQLite at `data/qbank.db` by default; set `QBANK_DATABASE_URL` to use another database.

## Known limits

- Files are read as text. Scanned PDFs and image-only slides are rejected with an explanation; figures are not read.
- Generation runs inside the web process. A restart mid-run marks the source as interrupted, with a Retry button.
- Sources over about 600,000 characters are refused; split a textbook into chapters.

## Credits

Fonts: Fraunces and Instrument Sans (SIL Open Font License). Icons: Lucide (ISC). Licences are in `app/static`.
