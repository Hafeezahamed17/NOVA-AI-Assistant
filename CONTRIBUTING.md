# Contributing to NOVA

Thanks for helping improve NOVA. Keep changes focused and explain what they
change in the pull request.

## Set up a development environment

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

## Run the checks

```powershell
python -m pytest -q
python -m compileall -q app.py config.py agent database
```

Tests use mocked model and search responses, so they do not need an API key or
live internet access. Do not add `.env`, API keys, or the local SQLite database
to a commit.

## Pull requests

- Describe the user-visible change and any setup changes.
- Include or update tests for changed behavior.
- Confirm the checks above pass before opening a pull request.
