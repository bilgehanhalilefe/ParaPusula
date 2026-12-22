@echo off
cd /d "%~dp0"
title ParaPusula
echo ParaPusula aciliyor, tarayici birazdan acilacak.
echo Uygulamayi kullanirken bu pencereyi kapatma.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
