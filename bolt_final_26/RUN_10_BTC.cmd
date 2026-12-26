@echo off
setlocal
cd /d "%~dp0"
echo BOLT 2.6 - 10 BTC files
echo 1. Fixed   2. One direction per set   3. Free 0/180   4. All three
choice /C 1234 /N /M "Mode: "
if errorlevel 4 (set "mode=all") else if errorlevel 3 (set "mode=free") else if errorlevel 2 (set "mode=set") else (set "mode=fixed")
set "budget=90"
set /p "budget=Seconds per file [90]: "
python batch.py --mode "%mode%" --seconds "%budget%"
pause
