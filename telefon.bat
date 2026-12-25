@echo off
cd /d "%~dp0"
title ParaPusula telefon surumu
chcp 65001 >nul
if not exist ".venv\Scripts\python.exe" (
  echo Python ortami bulunamadi. README dosyasindaki kurulum adimlarini yap.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import fastapi, sqlalchemy, pywebpush, segno, uvicorn, tzdata" 2>nul
if errorlevel 1 (
  echo Telefon surumunun paketleri kuruluyor, yalnizca ilk seferde olur...
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo Paketler kurulamadi. Internetini kontrol edip yeniden dene.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m server
pause
