# PyInstaller Spec Template (`Fingerprint.spec`)

Always include these before building the `.exe`:

```python
a = Analysis(
    ['fingerprint/launcher.py'],
    pathex=[],
    binaries=[],
    datas=[('App Icon.png', '.')],  # runtime asset
    hiddenimports=['customtkinter', 'PIL', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageTk', 'tkinter'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Fingerprint',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # silent — read launcher_errors.log for diagnostics
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    icon=['App Icon.png'],
)
```

Pitfall: `console=False` suppresses crash output. The `.exe` will appear to hang or crash silently. Always check `launcher_errors.log` (in the project root) after any `.exe` failure.
