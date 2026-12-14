# bili-audio Windows 一键安装
# 双击同目录下的「安装.bat」即可，不要直接右键运行这个 ps1。

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host ""
Write-Host "  bili-audio 安装程序" -ForegroundColor Cyan
Write-Host "  ────────────────────────────"
Write-Host ""

# 1. 找到同目录里的安装包
$wheel = Get-ChildItem $here -Filter 'bili_audio-*.whl' -File | Select-Object -First 1
if (-not $wheel) {
    Write-Host "  [失败] 找不到 bili_audio-*.whl。" -ForegroundColor Red
    Write-Host "         请把 zip 完整解压，再运行里面的「安装.bat」。"
    Read-Host "  按回车退出"
    exit 1
}
Write-Host "  ① 安装包: $($wheel.Name)"

# 2. 检查 Python
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host "  [失败] 没有找到 Python。" -ForegroundColor Red
    Write-Host "         请先安装 Python 3.10 或更高版本："
    Write-Host "         https://www.python.org/downloads/windows/"
    Write-Host "         安装时务必勾选 Add python.exe to PATH，装完再运行本程序。"
    Read-Host "  按回车退出"
    exit 1
}
Write-Host "  ② Python: $($python.Source)"

# 3. 安装 bili-audio
Write-Host "  ③ 正在安装，请稍等…"
& $python.Source -m pip install --user --upgrade --disable-pip-version-check --quiet $wheel.FullName
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [失败] pip 安装失败，请把上面的红色信息发给作者。" -ForegroundColor Red
    Read-Host "  按回车退出"
    exit 1
}

# 4. 准备工具目录：图标
$tool = Join-Path $env:LOCALAPPDATA 'bili-audio'
New-Item -ItemType Directory -Force -Path $tool | Out-Null
Copy-Item (Join-Path $here 'icon.ico') (Join-Path $tool 'icon.ico') -Force

# 5. 启动方式：优先用 pythonw 打开窗口（任务栏显示自己的图标，不闪黑框）。
#    没有 tkinter 的 Python 退回命令行窗口，至少还能用。
$pythonw = Join-Path (Split-Path $python.Source) 'pythonw.exe'
$tk = $false
try {
    & $python.Source -c "import tkinter" 2>$null
    $tk = ($LASTEXITCODE -eq 0)
} catch {
    $tk = $false
}

if ($tk -and (Test-Path $pythonw)) {
    $target = $pythonw
    $arguments = '-m bili_audio.gui'
    Write-Host "  ④ 打开方式: 窗口"
} else {
    $run = @(
        '@echo off',
        'setlocal',
        'title B站视频/音频提取',
        'echo.',
        'echo   先复制 B 站视频链接, 再双击本文件.',
        'echo.',
        'for /f "usebackq delims=" %%u in (`powershell -NoProfile -Command "Get-Clipboard -Raw"`) do set "URL=%%u"',
        'if not defined URL (',
        '  echo   剪贴板里没有链接. 先去 B 站复制地址栏里的链接.',
        '  echo.',
        '  pause',
        '  exit /b 1',
        ')',
        'set "OUT=%USERPROFILE%\Desktop\B站音频、视频"',
        'if not exist "%OUT%" md "%OUT%"',
        'echo.',
        'echo   正在下载到桌面「B站音频、视频」文件夹...',
        'echo.',
        'python -m bili_audio "%URL%" -o "%OUT%" -f mp3',
        'if errorlevel 1 (',
        '  echo.',
        '  echo   [失败] 看上面的提示',
        ') else (',
        '  echo.',
        '  echo   [完成] 文件在桌面「B站音频、视频」文件夹里',
        '  start "" "%OUT%"',
        ')',
        'echo.',
        'pause'
    ) -join "`r`n"
    [System.IO.File]::WriteAllText(
        (Join-Path $tool 'run.bat'), $run + "`r`n", [System.Text.Encoding]::GetEncoding(936)
    )
    $target = Join-Path $tool 'run.bat'
    $arguments = ''
    Write-Host "  ④ 打开方式: 命令行窗口（这台电脑的 Python 没有图形组件）"
}

# 6. 桌面图标
$desktop = [Environment]::GetFolderPath('Desktop')
# 快捷方式文件名不能带「/」，桌面上改用「、」。
Remove-Item (Join-Path $desktop '下载B站音频.lnk') -ErrorAction SilentlyContinue
$lnk = Join-Path $desktop 'B站视频、音频提取.lnk'
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($lnk)
$shortcut.TargetPath = $target
$shortcut.Arguments = $arguments
$shortcut.WorkingDirectory = $tool
$shortcut.IconLocation = (Join-Path $tool 'icon.ico') + ',0'
$shortcut.Description = '提取 B 站视频的声音或整段视频'
$shortcut.Save()

Write-Host ""
Write-Host "  安装完成。" -ForegroundColor Green
Write-Host "  桌面上多了一个「B站视频、音频提取」图标。"
Write-Host "  用法：在 B 站复制视频链接，双击图标，链接会自动填好，点「下载」就行。"
Write-Host ""
Read-Host "  按回车关闭"
