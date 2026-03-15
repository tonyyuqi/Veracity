# Setup Guide

This repository contains two separate `uv` projects, `server/` and `client/`. Install `uv` first, then set up both environments from the repository root.

```bash
# macOS
brew install uv

# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

```bash
uv sync --project server --locked
uv sync --project client --locked
```
