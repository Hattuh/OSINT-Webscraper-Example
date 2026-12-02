@echo off
REM ─────────────────────────────────────────────────────────────
REM  finance-scraper.bat  —  Windows CLI launcher
REM  Drop this .bat file in the same folder as scraper.py
REM  Then run it from any terminal or double-click it.
REM ─────────────────────────────────────────────────────────────

REM Optional: set your Anthropic API key here so you don't need to pass it every time
REM SET ANTHROPIC_API_KEY=sk-ant-YOUR_KEY_HERE

python "%~dp0scraper.py" %*
