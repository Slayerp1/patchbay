@echo off
rem Rebuilds Patchbay\Patchbay.exe. Quit Patchbay from the tray first.
cd /d "%~dp0"
.venv\Scripts\pyinstaller.exe -y --log-level ERROR --windowed --onedir --name Patchbay --icon "%~dp0patchbay.ico" --add-data "%~dp0app.html;." --hidden-import pr_helper --hidden-import notify --hidden-import github --hidden-import work --collect-submodules mcp.server.mcpserver --copy-metadata mcp --distpath . --workpath "%TEMP%\patchbay-build" --specpath "%TEMP%\patchbay-build" app.py
