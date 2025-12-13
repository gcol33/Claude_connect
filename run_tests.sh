#!/bin/bash
# Test runner for Terminal Connect

set -e

echo "================================"
echo "Terminal Connect Test Suite"
echo "================================"
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Track test results
BACKEND_TESTS_PASSED=0
FRONTEND_TESTS_PASSED=0

# Change to project directory
cd "$(dirname "$0")"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo -e "${YELLOW}Virtual environment not found. Creating...${NC}"
    python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install test dependencies
echo "Installing test dependencies..."
pip install -q -r requirements-test.txt

echo ""
echo "================================"
echo "Running Backend Tests"
echo "================================"
echo ""

# Run backend tests
cd backend

if pytest -v --cov=. --cov-report=term-missing --cov-report=html; then
    echo -e "${GREEN}✓ Backend tests passed${NC}"
    BACKEND_TESTS_PASSED=1
else
    echo -e "${RED}✗ Backend tests failed${NC}"
    BACKEND_TESTS_PASSED=0
fi

cd ..

echo ""
echo "================================"
echo "Running Frontend Tests"
echo "================================"
echo ""

# Check if node_modules exists
cd frontend

if [ ! -d "node_modules" ]; then
    echo "Installing frontend dependencies..."
    npm install
fi

# Run frontend tests
if npm test; then
    echo -e "${GREEN}✓ Frontend tests passed${NC}"
    FRONTEND_TESTS_PASSED=1
else
    echo -e "${RED}✗ Frontend tests failed${NC}"
    FRONTEND_TESTS_PASSED=0
fi

cd ..

# Summary
echo ""
echo "================================"
echo "Test Summary"
echo "================================"

if [ $BACKEND_TESTS_PASSED -eq 1 ]; then
    echo -e "${GREEN}✓ Backend tests: PASSED${NC}"
else
    echo -e "${RED}✗ Backend tests: FAILED${NC}"
fi

if [ $FRONTEND_TESTS_PASSED -eq 1 ]; then
    echo -e "${GREEN}✓ Frontend tests: PASSED${NC}"
else
    echo -e "${RED}✗ Frontend tests: FAILED${NC}"
fi

echo ""

# Generate coverage report
if [ $BACKEND_TESTS_PASSED -eq 1 ]; then
    echo "Backend coverage report: backend/htmlcov/index.html"
fi

if [ $FRONTEND_TESTS_PASSED -eq 1 ]; then
    echo "Frontend coverage report: frontend/coverage/index.html"
fi

echo ""

# Exit code
if [ $BACKEND_TESTS_PASSED -eq 1 ] && [ $FRONTEND_TESTS_PASSED -eq 1 ]; then
    echo -e "${GREEN}All tests passed!${NC}"
    exit 0
else
    echo -e "${RED}Some tests failed.${NC}"
    exit 1
fi
