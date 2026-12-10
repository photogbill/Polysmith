@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
call tools\env.bat
rem ============================================================================
rem  push.bat - commit everything and push to GitHub.
rem  Message: COMMIT_MESSAGE.txt at the repository root (written by whoever changed the files),
rem  else the first argument, else you are asked for one line. The message goes into CHANGELOG.md
rem  in the same commit. After a push the message file is moved to local\commit_messages\.
rem  The repository is public: a message may say only what Polysmith can do. Attribution lines and
rem  any word in local\commit_words.txt are refused (python -m polysmith.commit_check).
rem ============================================================================
where git >nul 2>nul
if errorlevel 1 goto nogit
if not exist .git goto norepo
if not defined PYX (
  call tools\find_python.bat
  set "PYX=!PYSYS!"
)

echo == Polysmith push ==
git status --short
echo.

set "MSGFILE=COMMIT_MESSAGE.txt"
set "USEFILE="
set "MSG=%~1"
if not "%MSG%"=="" goto checktyped
if not exist "%MSGFILE%" goto ask
for %%A in ("%MSGFILE%") do if %%~zA GTR 0 set "USEFILE=1"
if defined USEFILE goto fromfile
:ask
set /p "MSG=Commit message (Enter = 'update'): "
if "!MSG!"=="" set "MSG=update"
goto checktyped

:checktyped
>"%TEMP%\polysmith_msg.txt" echo !MSG!
!PYX! -m polysmith.commit_check "%TEMP%\polysmith_msg.txt"
if not errorlevel 1 goto commit
echo.
set "MSG="
goto ask

:fromfile
!PYX! -m polysmith.commit_check "%MSGFILE%"
if not errorlevel 1 goto fileok
echo.
echo Notepad opens with the message. Take those words out ^(say what Polysmith can now do^), save, close Notepad.
echo Nothing has been committed. To stop instead, close this window.
pause
start "" /wait notepad "%MSGFILE%"
goto fromfile
:fileok
echo -- committing with %MSGFILE%:
type "%MSGFILE%"
echo.
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd"') do set "TODAY=%%i"
if exist CHANGELOG.md goto append
echo # Changelog>CHANGELOG.md
echo.>>CHANGELOG.md
echo Each entry is the commit message push.bat was given. Newest at the bottom.>>CHANGELOG.md
echo.>>CHANGELOG.md
:append
echo ## !TODAY!>>CHANGELOG.md
echo.>>CHANGELOG.md
type "%MSGFILE%">>CHANGELOG.md
echo.>>CHANGELOG.md
echo.>>CHANGELOG.md

:commit
rem Never push what .gitignore excludes, even if git tracked it before. Nothing is removed from this PC.
git ls-files -ci --exclude-standard > "%TEMP%\polysmith_untrack.txt"
for %%A in ("%TEMP%\polysmith_untrack.txt") do if %%~zA GTR 0 (
  echo -- no longer pushing files that .gitignore excludes ^(they stay on this PC^)
  git rm -r -q --cached --pathspec-from-file="%TEMP%\polysmith_untrack.txt"
  if errorlevel 1 (
    echo Could not stop tracking the excluded files ^(git older than 2.26?^) - NOTHING was committed or pushed.
    pause
    exit /b 1
  )
)
git add -A
rem Size guard: no file over 50 MB and no more than 300 MB of new files in one push.
!PYX! -m polysmith.commit_check --staged
if errorlevel 1 goto toobig
if defined USEFILE git commit -F "%MSGFILE%"
if not defined USEFILE git commit -m "!MSG!"
if errorlevel 1 echo (nothing new to commit - pushing anything already committed)

git push
if not errorlevel 1 goto pushed
echo.
echo Push rejected - fetching the remote and retrying once with a rebase...
git pull --rebase
git push
if not errorlevel 1 goto pushed
echo.
echo Push still failing. Nothing is lost: your commit is local. Common causes:
echo   - not signed in: run  git push  once in a terminal to log in
echo   - a conflict: run  git status  and resolve the files it lists
pause
exit /b 1

:pushed
if not defined USEFILE goto done
if not exist local\commit_messages mkdir local\commit_messages
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "STAMP=%%i"
move /y "%MSGFILE%" "local\commit_messages\!STAMP!.txt" >nul
:done
echo.
echo Pushed. Latest commits:
git --no-pager log --oneline -n 5
pause
exit /b

:toobig
git reset -q
echo.
echo Nothing was committed and nothing was pushed. Every file is still on this PC.
echo Tell Claude what the list above shows, or add the folder to .gitignore, then run push.bat again.
pause
exit /b 1

:nogit
echo git is required: https://git-scm.com/download/win
pause
exit /b 1
:norepo
echo This folder is not a git repository.
pause
exit /b 1
