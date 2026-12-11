@echo off
rem ftirt - the ftir-translator command line (installed by ftirt-setup)
"%~dp0..\python\python.exe" -m ftir_translator.cli %*
