@echo off
cd /d "%~dp0"
python -m venv .venv || goto fail
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt || goto fail
python -m PyInstaller --noconfirm --clean --windowed --onedir --name PDFStudio main.py || goto fail
echo Build complete: dist\PDFStudio\PDFStudio.exe
pause
exit /b 0
:fail
echo Build failed. Check Python 3.12 and the error above.
pause
exit /b 1
