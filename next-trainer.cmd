@echo off
setlocal
if defined NEXT_TRAINER_PYTHON goto configured
set "NEXT_TRAINER_PYTHON=%~dp0venv\Scripts\python.exe"
if exist "%NEXT_TRAINER_PYTHON%" goto configured
set "NEXT_TRAINER_PYTHON=%~dp0..\python_embeded\python.exe"
:configured
if not exist "%NEXT_TRAINER_PYTHON%" (
  echo Missing Next Trainer Python. Set NEXT_TRAINER_PYTHON to the installed interpreter. 1>&2
  exit /b 2
)
set "NEXT_TRAINER_CALLER=%CD%"
pushd "%~dp0" || exit /b 2
"%NEXT_TRAINER_PYTHON%" -m mikazuki.agent_cli %*
set "NT_RESULT=%errorlevel%"
popd
exit /b %NT_RESULT%
