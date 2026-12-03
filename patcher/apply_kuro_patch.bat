@echo off
rem Drag "Ibara (Japan).iso" onto this file together with your ibara.zip (the original Ibara arcade ROM set, required),
rem and your ibarablk.zip for NOIR MODE (without the Black Label set the disc has Arcade and Arrange only).
rem Writes "Ibara KURO.iso" next to the ISO.
if "%~1"=="" (echo Drag your "Ibara (Japan).iso" and ibara.zip onto this file.& pause & exit /b 1)
set ISO=
set ROMS=
for %%A in (%*) do (
  if /i "%%~xA"==".zip" (call set ROMS=%%ROMS%% --rom "%%~A") else (set ISO=%%~A)
)
if not defined ISO (echo Drag your "Ibara (Japan).iso" too.& pause & exit /b 1)
for %%F in ("%ISO%") do set OUT=%%~dpFIbara KURO.iso
py -3 "%~dp0apply_kuro_patch.py" "%ISO%" "%OUT%" %ROMS% || python "%~dp0apply_kuro_patch.py" "%ISO%" "%OUT%" %ROMS%
pause
