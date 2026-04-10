@echo off
setlocal ENABLEDELAYEDEXPANSION

REM ===== CHANGE THESE PATHS IF NEEDED =====
set BOT_DIR=C:\Users\steph\RENKO
set VENV_PYTHON=%BOT_DIR%\.venv\Scripts\python.exe
set BOT_FILE=%BOT_DIR%\btc_renko_alpaca_exec_bot_v7_2.py
set LOG_DIR=%BOT_DIR%\btc_renko_exec_logs

REM ===== OPTIONAL: hardcode Alpaca paper keys here if you do NOT already use Windows env vars =====
REM set APCA_API_KEY_ID=YOUR_KEY_HERE
REM set APCA_API_SECRET_KEY=YOUR_SECRET_HERE

if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

:loop

echo [%date% %time%] Starting BTC Alpaca paper bot... >> "%LOG_DIR%\paper_bot_runner.log"

"%VENV_PYTHON%" "%BOT_FILE%" ^
  --mode paper ^
  --symbol BTC/USD ^
  --brick-size 250 ^
  --entry-notional-usd 250 ^
  --stop-loss-pct 1.5 ^
  --take-profit-pct 0.75 ^
  --use-ma-filter ^
  --ma-length 50 ^
  --use-stochastic-filter ^
  --stoch-k-len 5 ^
  --stoch-k-smooth 3 ^
  --stoch-d-len 3 ^
  --stoch-oversold 20 ^
  --stoch-overbought 80 ^
  --stoch-entry-mode kd_bias ^
  --execution-mode armed_stop ^
  --setup-expiry-bars 3 ^
  --max-entry-slip-points 125 ^
  --max-entry-slip-bricks 0.5 ^
  --max-extra-bricks-after-signal 0 ^
  --max-signal-bricks-in-minute 2 >> "%LOG_DIR%\paper_bot_stdout.log" 2>&1

set EXIT_CODE=%ERRORLEVEL%
echo [%date% %time%] Bot stopped with exit code %EXIT_CODE%. Restarting in 15 seconds... >> "%LOG_DIR%\paper_bot_runner.log"
timeout /t 15 /nobreak > nul
goto loop
