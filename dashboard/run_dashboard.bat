@echo off
REM Double-click to start the TTC weather-delay risk dashboard. Close this window to stop it.

REM run from the project folder (the folder above this one)
cd /d "%~dp0.."

REM find Python: Anaconda in the usual places, otherwise whatever "python" is on this computer
set PY=%USERPROFILE%\anaconda3\python.exe
if not exist "%PY%" set PY=%USERPROFILE%\anaconda\python.exe
if not exist "%PY%" set PY=python

REM install the dashboard packages the first time only
"%PY%" -c "import streamlit, altair, pydeck, joblib, sklearn, requests, openpyxl; from google.transit import gtfs_realtime_pb2" 2>nul || "%PY%" -m pip install -r dashboard\requirements.txt

"%PY%" -m streamlit run dashboard\app.py
pause
