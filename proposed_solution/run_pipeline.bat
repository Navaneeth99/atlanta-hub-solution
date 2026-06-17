@echo off
echo Atlanta First/Last-Mile Hub Solution Pipeline
echo ================================================

:: Use the venv from the value/ directory
set PYTHON="..\value\.venv\Scripts\python.exe"

echo.
echo Step 1: Hub placement optimization...
%PYTHON% scripts\01_place_hubs.py
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Step 1 failed. See output above.
    pause
    exit /b 1
)

echo.
echo Step 2: Building interactive maps...
%PYTHON% scripts\02_build_maps.py
if %ERRORLEVEL% NEQ 0 (
    echo ERROR: Step 2 failed. See output above.
    pause
    exit /b 1
)

echo.
echo ================================================
echo Pipeline complete!
echo Open these files in your browser:
echo   outputs\maps\01_isochrone_before.html
echo   outputs\maps\02_hub_placement.html
echo   outputs\maps\03_isochrone_after.html
echo   outputs\maps\04_comparison_dashboard.html
echo ================================================
pause
