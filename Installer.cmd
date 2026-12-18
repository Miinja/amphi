@echo off
rem Double-clic : installe Amphi, avec Python et Ollama s'ils manquent (voir installer.ps1)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer.ps1"
pause
