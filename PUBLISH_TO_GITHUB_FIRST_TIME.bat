@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo Quick PDF Edit by HTCONG V2.9 - First GitHub Publish

echo Target: https://github.com/htcongsgn/quick-pdf-edit-by-htcong
echo ============================================================
echo.

where git >nul 2>nul
if errorlevel 1 (
  echo [STOP] Git for Windows was not found.
  echo Install Git for Windows, then run this file again.
  echo https://git-scm.com/download/win
  pause
  exit /b 1
)

if not exist ".git" (
  git init -b main || goto :error
)

git add . || goto :error
git diff --cached --quiet
if errorlevel 1 (
  git commit -m "Release Quick PDF Edit by HTCONG v2.9" || goto :error
) else (
  echo No uncommitted files to commit.
)

git branch -M main || goto :error

git remote get-url origin >nul 2>nul
if errorlevel 1 (
  git remote add origin https://github.com/htcongsgn/quick-pdf-edit-by-htcong.git || goto :error
) else (
  git remote set-url origin https://github.com/htcongsgn/quick-pdf-edit-by-htcong.git || goto :error
)

echo.
echo Pushing main branch. GitHub may ask you to sign in...
git push -u origin main || goto :error

git rev-parse v2.9 >nul 2>nul
if errorlevel 1 (
  git tag -a v2.9 -m "Quick PDF Edit by HTCONG v2.9" || goto :error
)
git push origin v2.9 || goto :error

echo.
echo ============================================================
echo SUCCESS - source and tag v2.9 were pushed to GitHub.
echo Repository: https://github.com/htcongsgn/quick-pdf-edit-by-htcong
echo Next step: run BUILD_INSTALLER.bat

echo ============================================================
pause
exit /b 0

:error
echo.
echo [ERROR] Git operation failed. Read the message above.
pause
exit /b 1
