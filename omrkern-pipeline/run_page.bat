@echo off
rem Run the OMR pipeline on one page. Double-click, or drag a PDF onto this file.
cd /d "%~dp0"
set "PDF=%~1"
if "%PDF%"=="" set /p PDF=PDF file (drag it into this window and press Enter): 
set PDF=%PDF:"=%
set /p PAGE=Page number: 
set /p DRY=Dry run first, no agents (y/n)? 
if /i "%DRY%"=="y" (
  python omr.py run "%PDF%" --page %PAGE% --dry-run
  echo.
  set /p GO=Start the real run now (y/n)? 
)
if /i "%DRY%"=="y" if /i not "%GO%"=="y" goto end
python omr.py run "%PDF%" --page %PAGE%
:end
echo.
pause
