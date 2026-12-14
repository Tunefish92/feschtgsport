# Feschtgsport repository instructions

## Project

- Feschtgsport is a Python 3.11+ async data collector for Austrian supermarket
  prices, promotions and leaflets, with SQLite storage and a FastAPI web view.
- Source modules live in `feschtgsport/sources/`. Each source implements the
  collector protocol and must keep the rest of the collection working when it
  fails.
- The default test suite must not use live supermarket APIs.

## Development

- Before changing code, read this file and `pyproject.toml`.
- Install development dependencies with
  `python -m pip install -e ".[dev]"`.
- Run `pytest` for changes in Python or tests.
- Use `python -m feschtgsport` or `feschtgsport` for local CLI checks.
- Start the web UI locally with `feschtgsport serve`.
- Use `ruff format` on touched Python files when Ruff is available, and keep
  public functions and types documented with clear Python docstrings.
- Run the vulnerability check before adding or upgrading a package.
- Never commit `.env`, credentials, tokens, passwords or collected personal data.

## Tests and fixtures

- Add focused pytest cases in `tests/`.
- Reuse `tests/conftest.py` fixtures and synthetic API payloads.
- Test source failures and malformed or incomplete payloads when changing a
  collector.
- A live API check is optional and must not be required by the default suite.

## Git

- Work on `main` in small commits unless the user asks for a feature branch.
- Write commit subjects as `Area: what changed`; include a concise prose body
  for non-trivial changes.
- Do not push, publish, or add Claude/Copilot attribution trailers unless asked.
