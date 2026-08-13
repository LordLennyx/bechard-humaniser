@echo off
rem ===========================================================================
rem  Reconstruit "Bechard Humaniser Setup.exe" apres avoir arme la licence.
rem
rem  A lancer une fois que vous avez :
rem    1. cree votre paire de cles dans le Generateur de cle de licence ;
rem    2. clique sur "Installer la cle publique dans BH..." en designant
rem       le dossier  dist\Bechard Humaniser  de ce projet.
rem
rem  Sans cette etape, le setup produit une application qui refuse de
rem  demarrer chez vos clients : elle n'aura aucune cle publique pour
rem  verifier les licences que vous emettez.
rem ===========================================================================

setlocal
cd /d "%~dp0\.."

set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo.
    echo   Inno Setup est introuvable.
    echo   Installez-le depuis https://jrsoftware.org/isdl.php
    echo.
    exit /b 1
)

if not exist "dist\Bechard Humaniser\editeur.pub" (
    echo.
    echo   ATTENTION : dist\Bechard Humaniser\editeur.pub est absent.
    echo.
    echo   Le setup va se compiler, mais l'application refusera de demarrer
    echo   chez vos clients faute de pouvoir verifier une licence.
    echo.
    choice /c ON /n /m "   Continuer quand meme ? [O/N] "
    if errorlevel 2 exit /b 1
)

echo.
echo   Compilation en cours. Comptez une dizaine de minutes :
echo   1,1 Go a compresser au maximum.
echo.
"%ISCC%" "build\setup.iss"
if errorlevel 1 (
    echo.
    echo   La compilation a echoue.
    exit /b 1
)

echo.
echo   Termine : dist\Bechard Humaniser Setup.exe
echo.
endlocal
