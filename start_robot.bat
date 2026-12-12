@echo off
rem PyDeskRobot 一键启动
cd /d "%~dp0"
python main.py
if errorlevel 1 pause
