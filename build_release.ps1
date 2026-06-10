# 构建 Windows 可执行分发包到 release/DellFanController/
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

Set-Location $Root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "未找到虚拟环境 .venv，请先运行: python -m venv .venv && .\.venv\Scripts\pip install -r requirements.txt"
}

Write-Host "安装/更新 PyInstaller ..."
.\.venv\Scripts\pip install pyinstaller -q

Write-Host "清理旧构建产物 ..."
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "release") { Remove-Item -Recurse -Force "release" }

Write-Host "开始打包 ..."
.\.venv\Scripts\pyinstaller.exe DellFanController.spec --distpath release --workpath build --noconfirm

$DistDir = Join-Path $Root "release\DellFanController"
if (-not (Test-Path (Join-Path $DistDir "DellFanController.exe"))) {
    Write-Error "打包失败：未找到 DellFanController.exe"
}

Write-Host "复制配置模板与 ipmitool 目录结构 ..."
Copy-Item (Join-Path $Root "config.ini.example") (Join-Path $DistDir "config.ini.example") -Force

$IpmitoolDir = Join-Path $DistDir "Dell\SysMgt\bmc"
New-Item -ItemType Directory -Force -Path $IpmitoolDir | Out-Null
$Readme = @"
请将 ipmitool.exe 放置于此目录：

  Dell\SysMgt\bmc\ipmitool.exe

首次运行前，可将 config.ini.example 复制为 config.ini 并填写 iDRAC 连接信息。
"@
Set-Content -Path (Join-Path $IpmitoolDir "README.txt") -Value $Readme -Encoding UTF8

Write-Host ""
Write-Host "构建完成：$DistDir"
Write-Host "  运行: .\release\DellFanController\DellFanController.exe"
