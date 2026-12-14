# Feschtgsport

Python 3.11+ async collector for Austrian supermarket prices, promotions and
leaflets. It uses SQLite storage and a FastAPI web view.

## Commands

```bash
python -m pip install -e ".[dev]"
pytest
python -m feschtgsport sources
python -m feschtgsport try lidl-flugblatt --limit 2
python -m feschtgsport collect --plz 9020
python -m feschtgsport serve
```

## Structure

- `feschtgsport/` contains CLI, models, HTTP handling, units, storage and the
  FastAPI application.
- `feschtgsport/sources/` contains one unofficial API implementation per source.
- `tests/` contains the offline pytest suite; default tests must use recorded or
  synthetic payloads rather than live services.

## Engineering rules

- Read `pyproject.toml` before dependency or test changes.
- Preserve source isolation: one source failure must not stop other collectors.
- Keep third-party API requests conservative, use the existing HTTP retry
  behavior and respect rate limits.
- Document public functions and types with clear docstrings. Format touched
  Python files with Ruff when it is available.
- Check new or upgraded dependencies with the vulnerability-check skill first.
- Never commit `.env`, credentials, tokens, passwords or collected personal data.
- Update `README.md` or add a focused document when a source, endpoint or
  architecture changes.
- Run `pytest` after code or test changes.

## Git

The repository uses `main`; keep changes small and use `feature/<topic>` or
`fix/<topic>` branches for risky work. Commit subjects use
`Area: what changed`. Do not push or publish unless the user explicitly asks.
