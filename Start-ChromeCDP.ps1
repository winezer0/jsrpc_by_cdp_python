<#
.SYNOPSIS
    启动Chrome浏览器并开启CDP调试模式

.DESCRIPTION
    该脚本用于启动Chrome浏览器并开启Chrome DevTools Protocol (CDP)调试模式
    支持自定义端口、用户数据目录等参数

.PARAMETER Port
    CDP调试端口号，默认为9222

.PARAMETER UserDataDir
    Chrome用户数据目录路径，默认为临时目录

.PARAMETER ChromePath
    Chrome浏览器可执行文件路径，自动检测默认安装路径

.PARAMETER RemoteDebugging
    是否启用远程调试，启用后允许非localhost访问

.PARAMETER Headless
    是否以无头模式运行

.EXAMPLE
    .\Start-ChromeCDP.ps1
    使用默认参数启动Chrome并开启CDP调试

.EXAMPLE
    .\Start-ChromeCDP.ps1 -Port 9223 -RemoteDebugging
    使用端口9223启动并启用远程调试

.EXAMPLE
    .\Start-ChromeCDP.ps1 -Headless
    以无头模式启动Chrome

.NOTES
    作者: Assistant
    日期: 2026-05-19
#>

param(
    [Parameter(Mandatory = $false)]
    [int]$Port = 9222,

    [Parameter(Mandatory = $false)]
    [string]$UserDataDir = "C:\chrome-debug-profile",

    [Parameter(Mandatory = $false)]
    [string]$ChromePath = "",

    [Parameter(Mandatory = $false)]
    [switch]$RemoteDebugging,

    [Parameter(Mandatory = $false)]
    [switch]$Headless
)

function Write-Info {
    param([string]$Message)
    Write-Host "[INFO] $Message" -ForegroundColor Cyan
}

function Write-Success {
    param([string]$Message)
    Write-Host "[SUCCESS] $Message" -ForegroundColor Green
}

function Write-Error-Custom {
    param([string]$Message)
    Write-Host "[ERROR] $Message" -ForegroundColor Red
}

function Find-ChromePath {
    # 常见的Chrome安装路径
    $possiblePaths = @(
        "C:\Program Files\Google\Chrome\Application\chrome.exe",
        "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
        "$env:PROGRAMFILES\Google\Chrome\Application\chrome.exe",
        "$env:PROGRAMFILES(X86)\Google\Chrome\Application\chrome.exe"
    )

    foreach ($path in $possiblePaths) {
        if (Test-Path $path) {
            return $path
        }
    }
    return ""
}

function Start-ChromeWithCDP {
    param(
        [string]$ChromeExe,
        [int]$Port,
        [string]$UserDataDir,
        [bool]$RemoteDebugging,
        [bool]$Headless
    )

    # 检查是否有Chrome正在运行
    $existingChrome = Get-Process -Name chrome -ErrorAction SilentlyContinue
    if ($existingChrome) {
        Write-Info "检测到Chrome正在运行 (进程数: $($existingChrome.Count))"
        Write-Info "Chrome会合并到现有实例，导致CDP参数不生效"
    }

    Write-Info "固定使用用户数据目录: $UserDataDir"

    # 构建启动参数
    $arguments = @(
        "--remote-debugging-port=$Port",
        "--no-first-run",
        "--no-default-browser-check"
    )

    if (-not (Test-Path $UserDataDir)) {
        Write-Info "创建用户数据目录: $UserDataDir"
        New-Item -ItemType Directory -Path $UserDataDir -Force | Out-Null
    }
    $arguments += "--user-data-dir=$UserDataDir"
    Write-Info "使用独立用户数据目录，避免与现有Chrome冲突"

    # 启用远程调试
    if ($RemoteDebugging) {
        $arguments += "--remote-allow-origins=*"
        Write-Info "已启用远程调试模式"
    }

    # 无头模式
    if ($Headless) {
        $arguments += "--headless=new"
        Write-Info "已启用无头模式"
    }

    Write-Info "Chrome路径: $ChromeExe"
    Write-Info "CDP端口: $Port"
    Write-Info "启动参数: $($arguments -join ' ')"

    # 启动Chrome
    try {
        $process = Start-Process -FilePath $ChromeExe -ArgumentList $arguments -PassThru
        Write-Success "Chrome已成功启动，进程ID: $($process.Id)"
        
        # 等待端口监听
        Write-Info "等待CDP端口就绪..."
        $maxWait = 10
        $portReady = $false
        
        for ($i = 0; $i -lt $maxWait; $i++) {
            Start-Sleep -Seconds 1
            $portCheck = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
            if ($portCheck) {
                $portReady = $true
                break
            }
            Write-Host "." -NoNewline
        }
        Write-Host ""
        
        if ($portReady) {
            Write-Success "CDP端口已就绪!"
            Write-Info "CDP调试地址: http://localhost:$Port"
            Write-Info "CDP WebSocket地址: ws://localhost:$Port"
            Write-Info ""
            Write-Info "使用方法:"
            Write-Info "  1. 在浏览器中访问 http://localhost:$Port 查看调试页面"
            Write-Info "  2. 使用Python脚本通过CDP协议连接: ws://localhost:$Port"
            Write-Info "  3. 使用Chrome DevTools连接调试"
        } else {
            Write-Error-Custom "CDP端口未就绪，可能启动失败"
            Write-Info "请尝试:"
            Write-Info "  1. 关闭所有Chrome窗口后重试"
            Write-Info "  2. 使用不同的端口: .\Start-ChromeCDP.ps1 -Port 9223"
            Write-Info "  3. 使用独立用户数据目录: .\Start-ChromeCDP.ps1 -UserDataDir `"C:\ChromeCDP`""
        }
        
        return $process
    }
    catch {
        Write-Error-Custom "启动Chrome失败: $_"
        return $null
    }
}

# 主程序
Write-Info "=== Chrome CDP调试模式启动器 ==="

# 查找Chrome路径
if ($ChromePath -eq "") {
    $ChromePath = Find-ChromePath
}

if ($ChromePath -eq "" -or -not (Test-Path $ChromePath)) {
    Write-Error-Custom "未找到Chrome浏览器，请手动指定Chrome路径"
    Write-Info "使用参数: -ChromePath `"你的Chrome路径`""
    exit 1
}

# 检查端口是否被占用
$portInUse = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
if ($portInUse) {
    Write-Info "端口 $Port 已被占用，可能已有Chrome在调试模式运行"
    Write-Info "您可以使用其他端口: .\Start-ChromeCDP.ps1 -Port 9223"
    exit 1
}

# 启动Chrome
Start-ChromeWithCDP -ChromeExe $ChromePath -Port $Port -UserDataDir $UserDataDir -RemoteDebugging $RemoteDebugging -Headless $Headless
