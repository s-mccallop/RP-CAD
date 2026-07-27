@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 install_rp_cad_map.py
) else (
  python install_rp_cad_map.py
)
pause
