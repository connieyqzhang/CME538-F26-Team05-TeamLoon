@echo off
REM Double-click to record the live TTC feed every 5 minutes (for comparing past days). Close the window to stop.
cd /d "%~dp0.."
set PY=%USERPROFILE%\anaconda3\python.exe
if not exist "%PY%" set PY=%USERPROFILE%\anaconda\python.exe
if not exist "%PY%" set PY=python
"%PY%" dashboard\live_logger.py
pause
