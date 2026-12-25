@echo off
rem Run from source: needs uv
cd /d "%~dp0"
start "" uvw run pythonw player.py %*
