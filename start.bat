@echo off
rem Render Studio: double-click to start. Sets itself up on the first run.
setlocal
cd /d "%~dp0"
title Render Studio
set "URL=http://127.0.0.1:8765"
set "PY=backend\.venv\Scripts\python.exe"

rem Already running? Just open the page.
powershell -NoProfile -Command "try { Invoke-WebRequest %URL%/api/settings -UseBasicParsing -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
  if not defined RS_NO_BROWSER start "" %URL%
  exit /b 0
)

rem 1. Python packages for the server (first run only)
if not exist "%PY%" (
  echo Setting up the Python packages - first run only...
  python -m venv backend\.venv || goto :fail
  "%PY%" -m pip install --disable-pip-version-check -q -r backend\requirements.txt || goto :fail
)

rem 2. The web page (first run only; delete frontend\dist to rebuild after changing the UI code)
if not exist "frontend\dist\index.html" (
  echo Building the web page - first run only...
  pushd frontend
  call pnpm install || (popd & goto :fail)
  call pnpm build || (popd & goto :fail)
  popd
)

rem 3. The AI tools (Real-ESRGAN, RIFE)
if not exist "tools\realesrgan\realesrgan-ncnn-vulkan.exe" "%PY%" scripts\fetch_tools.py || goto :fail
if not exist "tools\rife\rife-ncnn-vulkan.exe" "%PY%" scripts\fetch_tools.py || goto :fail

rem 4. Open the browser as soon as the server answers (set RS_NO_BROWSER=1 to skip), and run the server here.
if not defined RS_NO_BROWSER start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 120; $i++) { try { Invoke-WebRequest %URL%/api/settings -UseBasicParsing -TimeoutSec 1 | Out-Null; Start-Process '%URL%'; break } catch { Start-Sleep -Milliseconds 500 } }"
echo.
echo   Render Studio is running at %URL%
echo   Keep this window open while you use it.
echo   To stop: press Ctrl+C here. A running job is paused and can be resumed from History.
echo.
"%PY%" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --log-level warning
exit /b 0

:fail
echo.
echo Setup didn't finish. See the messages above.
pause
exit /b 1
