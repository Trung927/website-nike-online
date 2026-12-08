@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo NIKE ONLINE - Demo OOAD
where py >nul 2>nul
if not errorlevel 1 (
  echo Truy cap http://127.0.0.1:8000
  start "" "http://127.0.0.1:8000"
  py server.py
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Chua tim thay Python. Cai Python 3.9+ va chon Add Python to PATH.
    pause
    exit /b 1
  )
  start "" "http://127.0.0.1:8000"
  python server.py
)
pause
