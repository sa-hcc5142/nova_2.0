@echo off
setlocal
set "PATH=C:\Program Files\nodejs;%PATH%"
cd /d "%~dp0"
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul
if not errorlevel 1 (
  echo Port 8000 is already in use. Close the application using it, then try again.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating DevShelf Python environment...
  py -3 -m venv .venv
  if errorlevel 1 goto error
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
if not exist "frontend\node_modules" (
  pushd frontend
  call npm.cmd install
  if errorlevel 1 goto error_pop
  popd
)
pushd frontend
call npm.cmd run build
if errorlevel 1 goto error_pop
popd
start "DevShelf server" /min ".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
for /L %%i in (1,1,30) do (
  curl.exe -s -f -o nul http://127.0.0.1:8000/api/health
  if not errorlevel 1 goto ready
  powershell.exe -NoProfile -Command "Start-Sleep -Seconds 1"
)
echo DevShelf did not become healthy at http://127.0.0.1:8000/api/health. Review the server window above.
pause
exit /b 1
:ready
start "DevShelf" "http://127.0.0.1:8000"
exit /b 0
:error_pop
popd
:error
echo DevShelf could not start. Review the error above.
pause
exit /b 1
