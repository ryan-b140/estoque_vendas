@echo off
chcp 65001 >nul
title Estoque e Vendas
python servidor.py
if errorlevel 1 (
  echo.
  echo Nao consegui iniciar. Confira se o Python esta instalado: https://www.python.org/downloads/
  pause
)
