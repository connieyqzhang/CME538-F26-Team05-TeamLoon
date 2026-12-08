@echo off
REM Sends today's weather-delay text alerts to everyone who signed up on the dashboard.
REM Add this file to Windows Task Scheduler to run every morning (e.g. 6:00).
REM For tomorrow's alerts in the evening, run:  dashboard\run_notify.bat tomorrow
cd /d "%~dp0.."
set PY=%USERPROFILE%\anaconda3\python.exe
if not exist "%PY%" set PY=%USERPROFILE%\anaconda\python.exe
if not exist "%PY%" set PY=python
"%PY%" dashboard\notify.py %1
