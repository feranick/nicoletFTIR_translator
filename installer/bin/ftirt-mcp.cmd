@echo off
rem ftirt-mcp - the MCP server (stdio; installed by ftirt-setup)
"%~dp0..\python\python.exe" -m ftir_translator.mcp_server %*
