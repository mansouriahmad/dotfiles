# Install the nvim colorschemes into VS Code (Windows). One local extension,
# nothing from the marketplace.
#
#   git clone <dotfiles repo> $HOME\Dotfiles
#   powershell -ExecutionPolicy Bypass -File $HOME\Dotfiles\vscode\install.ps1
#
# Safe to re-run (reinstalls, picking up rebuilt themes). Restart VS Code afterwards.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

# `code` is on PATH after a normal install; otherwise use the default install paths.
$code = (Get-Command code.cmd -ErrorAction SilentlyContinue).Source
if (-not $code) {
  $code = @(
    "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd",  # user installer
    "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd"            # system installer
  ) | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $code) { throw 'VS Code CLI not found. Install VS Code, or add its bin folder to PATH.' }

& $code --install-extension (Join-Path $here 'nvim-themes.vsix') --force

Write-Host ''
Write-Host 'Done. Restart VS Code, then Ctrl+K Ctrl+T to pick a theme (VoiceKit, Nightfox, Tokyonight Night, ...).'
