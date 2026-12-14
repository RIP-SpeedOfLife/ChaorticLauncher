@echo off
chcp 65001 >nul
rem Gera o ChaorticLauncher.exe (portatil, na pasta do projeto) e o instalador
rem "Instalar Chaortic Launcher.exe" (nesta pasta installers\windows).
cd /d "%~dp0..\.."
echo Gerando ChaorticLauncher.exe e o instalador (leva 2-4 minutos)...
set PY=py -3
%PY% -c "import sys" 2>nul || set PY=python
%PY% -m pip install --quiet --upgrade pyinstaller -r requirements.txt

rem 1) o launcher (portatil: com uma pasta "dados" ao lado ele usa ela)
%PY% -m PyInstaller --noconfirm --onefile --windowed --name ChaorticLauncher ^
  --specpath build --icon "%CD%\assets\icon.ico" --add-data "%CD%\assets;assets" --add-data "%CD%\core\lang;core\lang" ^
  --collect-all customtkinter main.py
if not exist dist\ChaorticLauncher.exe goto erro

rem 2) o instalador, com o launcher dentro
%PY% -m PyInstaller --noconfirm --onefile --windowed --name "Instalar Chaortic Launcher" ^
  --specpath build --paths "%CD%" --icon "%CD%\assets\icon.ico" --add-data "%CD%\assets;assets" --add-data "%CD%\core\lang;core\lang" ^
  --add-data "%CD%\dist\ChaorticLauncher.exe;." --collect-all customtkinter ^
  installers\windows\instalador.py
if not exist "dist\Instalar Chaortic Launcher.exe" goto erro

copy /y dist\ChaorticLauncher.exe . >nul
copy /y "dist\Instalar Chaortic Launcher.exe" installers\windows\ >nul
echo.
echo Pronto!
echo  - ChaorticLauncher.exe ................................ para voce (usa a pasta "dados" daqui)
echo  - installers\windows\Instalar Chaortic Launcher.exe ... mande este para o seu amigo
goto fim
:erro
echo Algo deu errado. Veja as mensagens acima.
:fim
pause
