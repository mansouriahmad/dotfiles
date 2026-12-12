#!/usr/bin/env bash
# Install the nvim colorschemes into VS Code (Linux/macOS twin of install.ps1).
# One local extension, nothing from the marketplace. Safe to re-run.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

command -v code >/dev/null || { echo "  skip   VS Code themes (no 'code' on PATH)"; exit 0; }

if code --install-extension "$here/nvim-themes.vsix" --force >/dev/null 2>&1; then
  echo "  vscode nvim-themes.vsix installed"
else
  echo "  fail   nvim-themes.vsix (run: code --install-extension $here/nvim-themes.vsix)"
fi
