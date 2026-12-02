# Launcher Python Template (`launcher.py` fixes)

## `VENV_PYTHON` selection (line 28–31)

Always prefer Python 3.11 (which has `customtkinter`, `fastapi`, `httpx`, `playwright`) over the Hermes agent venv (missing modules):

```python
VENV_PYTHON = Path("C:/Users/rizki/AppData/Local/Programs/Python/Python311/python.exe")
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path("C:/Users/rizki/.hermes/hermes-agent/venv/Scripts/python.exe")
if not VENV_PYTHON.exists():
    VENV_PYTHON = Path(sys.executable)
```

Pitfall: the Hermes agent venv Python does NOT have `fastapi`, `httpx`, `playwright`, `customtkinter`, etc. If `VENV_PYTHON` points there, `python -m fingerprint.web.app` crashes on import; the launcher shows `Status: Starting —` forever (`Port: —`, `URL: —`).

## `_run_server()` `os` shadow fix (line 368)

Correct (no shadow):

```python
try:
    import tempfile
    null_fh = open(os.devnull, "w")
    ...
```

Broken (shadows module-level `os`):

```python
import tempfile, os  # WRONG — creates local `os`, breaks `os.devnull`
```

## `_uptime_job` initialization (line 150)

Always initialize before `_stop()` can access it:

```python
self._uptime_job: int | None = None
```

Without this, clicking "Stop Dashboard" raises `AttributeError: '_tkinter.tkapp' object has no attribute '_uptime_job'`.
