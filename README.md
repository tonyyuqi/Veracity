# Setup Guide

This project uses [`uv`](https://docs.astral.sh/uv/) for Python and dependency management.

## 1. Install `uv`

Choose one of the official installation methods below.

### macOS

```bash
brew install uv
```

### macOS / Linux

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Windows (PowerShell)

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

## 2. Set up the project environment

From the project root, run:

```bash
uv sync --frozen
```
