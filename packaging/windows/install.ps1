# bili-audio Windows 一键安装
# 双击同目录下的「安装.bat」即可，不要直接右键运行这个 ps1。

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host ""
Write-Host "  bili-audio 安装程序" -ForegroundColor Cyan
Write-Host "  ────────────────────────────"
Write-Host ""

# 1. 找到安装来源：同目录的 wheel（Releases 安装包），否则退回到源码目录
$wheel = Get-ChildItem $here -Filter 'bili_audio-*.whl' -File | Select-Object -First 1
$sourceRoot = $null
if (-not $wheel) {
    $repoRoot = Split-Path -Parent (Split-Path -Parent $here)
    if ((Test-Path -LiteralPath (Join-Path $repoRoot 'pyproject.toml')) -and
        (Test-Path -LiteralPath (Join-Path $repoRoot 'bili_audio'))) {
        $sourceRoot = $repoRoot
    }
}
if (-not $wheel -and -not $sourceRoot) {
    Write-Host "  [失败] 找不到安装文件。" -ForegroundColor Red
    Write-Host "         如果是从 GitHub 首页「Code → Download ZIP」下载的源码包，"
    Write-Host "         请到压缩包根目录双击「安装.bat」；或者到 Releases 页面"
    Write-Host "         下载 bili-audio-windows-setup.zip，再运行里面的「安装.bat」。"
    Read-Host "  按回车退出"
    exit 1
}
if ($wheel) {
    Write-Host "  ① 安装包: $($wheel.Name)"
} else {
    Write-Host "  ① 安装来源: 源代码（$sourceRoot）"
}

# 2. 检查 Python：优先 python，其次 py -3；必须是 3.10 以上，且能真正运行
$pythonExe = $null
foreach ($cand in @(
    @{ name = 'python'; prefix = @() },
    @{ name = 'py'; prefix = @('-3') }
)) {
    $cmd = Get-Command $cand.name -ErrorAction SilentlyContinue
    if (-not $cmd) { continue }
    & $cmd.Source @($cand.prefix) -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 2)" 2>$null
    if ($LASTEXITCODE -ne 0) { continue }
    $found = (& $cmd.Source @($cand.prefix) -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1)
    if ($found -and (Test-Path -LiteralPath $found.Trim())) {
        $pythonExe = $found.Trim()
        break
    }
}
if (-not $pythonExe) {
    Write-Host "  [失败] 没有找到可用的 Python 3.10 或更高版本。" -ForegroundColor Red
    Write-Host "         请先安装 Python：https://www.python.org/downloads/windows/"
    Write-Host "         安装时请勾选：Add python.exe to PATH，并且不要取消 pip。"
    Write-Host "         装完后重新运行这个安装包。"
    Read-Host "  按回车退出"
    exit 1
}
Write-Host "  ② Python: $pythonExe"

# 3. 安装 bili-audio（没有 pip 就先用 ensurepip 试着装）
Write-Host "  ③ 正在安装，请稍等…"
& $pythonExe -m pip --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "     这个 Python 没有 pip，正在初始化…"
    & $pythonExe -m ensurepip --upgrade 2>&1 | Out-Null
    & $pythonExe -m pip --version 2>$null | Out-Null
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [失败] 这个 Python 没有 pip，也没能自动装好。" -ForegroundColor Red
    Write-Host "         请重新运行 python.org 的安装包，选 Modify 或 Repair，把 pip 勾上；"
    Write-Host "         或者手动运行：`"$pythonExe`" -m ensurepip --upgrade"
    Read-Host "  按回车退出"
    exit 1
}
if ($wheel) {
    & $pythonExe -m pip install --user --upgrade --disable-pip-version-check --quiet $wheel.FullName
} else {
    Write-Host "     从源码安装，需要联网下载构建工具，请稍等…"
    & $pythonExe -m pip install --user --upgrade --disable-pip-version-check $sourceRoot
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "  [失败] 安装失败，请把上面的提示发给作者。" -ForegroundColor Red
    Read-Host "  按回车退出"
    exit 1
}

# 4. 准备工具目录：图标
$tool = Join-Path $env:LOCALAPPDATA 'bili-audio'
New-Item -ItemType Directory -Force -Path $tool | Out-Null
Copy-Item (Join-Path $here 'icon.ico') (Join-Path $tool 'icon.ico') -Force

# 5. 启动方式：优先用 pythonw 打开窗口（任务栏显示自己的图标，不闪黑框）。
#    没有 tkinter 的 Python 退回命令行窗口，至少还能用。
$pythonw = Join-Path (Split-Path $pythonExe) 'pythonw.exe'
$tk = $false
try {
    & $pythonExe -c "import tkinter" 2>$null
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
        ('"' + $pythonExe + '" -m bili_audio "%URL%" -o "%OUT%" -f mp3'),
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
Write-Host "  用法：在 B 站复制视频链接，双击图标，点「解析」，勾选后点「下载选中」。"
Write-Host ""
Read-Host "  按回车关闭"
