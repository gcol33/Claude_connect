@echo off
REM Claude Connect - Windows Startup Script
REM This launches the server in WSL

echo Starting Claude Connect in WSL...
echo.

REM Change to the project directory and run the server
wsl bash -c "cd '/mnt/c/Users/Gilles Colling/Documents/dev/claude_connect' && bash run.sh"

echo.
echo Server stopped.
pause
