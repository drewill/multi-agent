@echo off
setlocal
cd /d "%~dp0"
docker info >nul 2>&1
if errorlevel 1 (
 echo Start Docker Desktop in Linux containers mode and try again.
 pause
 exit /b 1
)
if not exist .env (
 copy .env.example .env >nul
 echo Fill in your API key, base URL and model name. Save and close Notepad.
 start /wait "" notepad.exe .env
)
powershell -NoProfile -Command "$s=Get-Content -Raw .env; foreach($k in 'DEEPSEEK_FLASH_KEY','DEEPSEEK_FLASH_URL','CHAT_MODEL'){if($s -notmatch ('(?m)^'+$k+'=[^\s]+')){Write-Host 'Missing' $k; exit 1}}"
if errorlevel 1 (
 start "" notepad.exe .env
 echo Save .env and run start.bat again.
 pause
 exit /b 1
)
docker compose up --build -d --wait --wait-timeout 240
if errorlevel 1 goto failed
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $html=(Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/).Content; if(!$html.Contains('/api/interviews')){exit 1}; Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/vendor/vue.global.js | Out-Null"
if errorlevel 1 goto failed
start "" http://127.0.0.1:8000/
exit /b 0
:failed
docker compose logs --tail 60 interview
pause
exit /b 1
