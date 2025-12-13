@echo off
REM Test runner for Terminal Connect (Windows)

echo ================================
echo Terminal Connect Test Suite
echo ================================
echo.

REM Change to project directory
cd /d %~dp0

REM Check if virtual environment exists
if not exist "venv\" (
    echo Virtual environment not found. Creating...
    python -m venv venv
)

REM Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM Install test dependencies
echo Installing test dependencies...
pip install -q -r requirements-test.txt

echo.
echo ================================
echo Running Backend Tests
echo ================================
echo.

REM Run backend tests
cd backend

pytest -v --cov=. --cov-report=term-missing --cov-report=html

if %ERRORLEVEL% EQU 0 (
    echo [32m√ Backend tests passed[0m
    set BACKEND_PASSED=1
) else (
    echo [31m× Backend tests failed[0m
    set BACKEND_PASSED=0
)

cd ..

echo.
echo ================================
echo Running Frontend Tests
echo ================================
echo.

REM Check if node_modules exists
cd frontend

if not exist "node_modules\" (
    echo Installing frontend dependencies...
    call npm install
)

REM Run frontend tests
call npm test

if %ERRORLEVEL% EQU 0 (
    echo [32m√ Frontend tests passed[0m
    set FRONTEND_PASSED=1
) else (
    echo [31m× Frontend tests failed[0m
    set FRONTEND_PASSED=0
)

cd ..

REM Summary
echo.
echo ================================
echo Test Summary
echo ================================

if %BACKEND_PASSED%==1 (
    echo [32m√ Backend tests: PASSED[0m
) else (
    echo [31m× Backend tests: FAILED[0m
)

if %FRONTEND_PASSED%==1 (
    echo [32m√ Frontend tests: PASSED[0m
) else (
    echo [31m× Frontend tests: FAILED[0m
)

echo.

REM Generate coverage report
if %BACKEND_PASSED%==1 (
    echo Backend coverage report: backend\htmlcov\index.html
)

if %FRONTEND_PASSED%==1 (
    echo Frontend coverage report: frontend\coverage\index.html
)

echo.

REM Exit code
if %BACKEND_PASSED%==1 if %FRONTEND_PASSED%==1 (
    echo [32mAll tests passed![0m
    exit /b 0
) else (
    echo [31mSome tests failed.[0m
    exit /b 1
)
