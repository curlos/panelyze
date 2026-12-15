# Builds the standalone Windows app ("dist\Panelyze\Panelyze.exe"), and its installer ("dist\Panelyze-Setup.exe", the one download) to upload to GitHub Releases, so people can download it and double-click it. They don't need Python, a terminal or anything else.
#
# This is for developers only, on a Windows PC with Python 3.11 installed (see CONTRIBUTING.md). Run it from the repo:
#   powershell -ExecutionPolicy Bypass -File .\build_windows_app.ps1
#
# What it does (the same steps as build_mac_app.sh):
#   1. Makes its own venv ("venv-windows-build") from requirements.txt. On Windows that installs PyTorch for the CPU, which works on every PC, so the dev venv's GPU PyTorch (AMD's or NVIDIA's, gigabytes) never goes in the app.
#   2. Downloads waifu2x (the image upscaler) to bundle it with the app.
#   3. Builds the small panels-only Magi model if it hasn't been built yet.
#   4. Packages everything with "flet pack" (PyInstaller) into dist\Panelyze.
#   5. Runs the app's self-test ("--self-test") on the built app, and only goes on if everything works.
#   6. Makes its installer with Inno Setup (windows_installer.iss). No zip: one download is simpler.

$ErrorActionPreference = "Stop"

$RepoDir = $PSScriptRoot
$BuildVenvDir = Join-Path $RepoDir "venv-windows-build"
$Python = Join-Path $BuildVenvDir "Scripts\python.exe"
$BuildAssetsDir = Join-Path $RepoDir "build-assets"
# "flet pack" deletes a "build" folder in whatever folder it runs from, so it runs from here instead of the repo.
$PackDir = Join-Path $BuildAssetsDir "pack"
$DistDir = Join-Path $RepoDir "dist"
$AppDir = Join-Path $DistDir "Panelyze"
$AppExe = Join-Path $AppDir "Panelyze.exe"
$SetupPath = Join-Path $DistDir "Panelyze-Setup.exe"
$Waifu2xVersion = "20250915"
$Waifu2xDir = Join-Path $BuildAssetsDir "waifu2x"
# The version users see (the .exe's Properties, the installer, and the GitHub release "v0.1.0"): APP_VERSION in panelyze/default_settings.py, the one place to change it.
$AppVersion = (Select-String -Path (Join-Path $RepoDir "panelyze\default_settings.py") -Pattern '^APP_VERSION = "([0-9.]+)"').Matches[0].Groups[1].Value
if (-not $AppVersion) { throw "APP_VERSION wasn't found in panelyze\default_settings.py." }

function Invoke-Checked {
    # Runs a program and stops the build if it fails (PowerShell doesn't stop on a program's error code by itself).
    & $args[0] @($args | Select-Object -Skip 1)
    if ($LASTEXITCODE -ne 0) { throw "Failed ($LASTEXITCODE): $($args -join ' ')" }
}

function Assert-AppClosed {
    # Packaging deletes the old dist\Panelyze first: with the built app open, Windows keeps its .exe but the rest is deleted under it, and every tab breaks (seen 2026-12-06).
    $open = Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($AppDir, [StringComparison]::OrdinalIgnoreCase) }
    if ($open) { throw "Close the built Panelyze first (dist\Panelyze is open: $($open.ProcessName -join ', '))." }
}

Assert-AppClosed
New-Item -ItemType Directory -Force $BuildAssetsDir | Out-Null

# 1. The build venv: Python 3.11 (tokenizers has no Windows build for 3.12), the app's packages, and PyInstaller (only needed for building, so it's not in requirements.txt).
if (-not (Test-Path $Python)) {
    Write-Host "Making the build venv (venv-windows-build)..."
    Invoke-Checked py -3.11 -m venv $BuildVenvDir
}
Write-Host "Installing the app's packages in the build venv..."
Invoke-Checked $Python -m pip install --quiet --upgrade pip
Invoke-Checked $Python -m pip install --quiet -r (Join-Path $RepoDir "requirements.txt") "pyinstaller==6.11.1"
# Newer Pillow and requests than two libraries ask for, for their security fixes (see requirements-overrides.txt).
Invoke-Checked $Python -m pip install --quiet --no-deps -r (Join-Path $RepoDir "requirements-overrides.txt")
# The GPU PyTorch must never be packaged: only the CPU one works on every PC.
$TorchVersion = & $Python -c "import torch; print(torch.__version__)"
if ($TorchVersion -match "\+(rocm|cu)") { throw "The build venv has a GPU PyTorch ($TorchVersion). Delete venv-windows-build and run this again." }

# 2. waifu2x: only the program and the two models the app uses (the default fast one and the best-quality one).
if (-not (Test-Path (Join-Path $Waifu2xDir "waifu2x-ncnn-vulkan.exe")) -or -not (Test-Path (Join-Path $Waifu2xDir "models-upconv_7_anime_style_art_rgb"))) {
    Write-Host "Downloading waifu2x $Waifu2xVersion..."
    $DownloadDir = Join-Path ([System.IO.Path]::GetTempPath()) "panelyze-waifu2x-$Waifu2xVersion"
    Remove-Item -Recurse -Force $DownloadDir -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $DownloadDir | Out-Null
    $ZipFile = Join-Path $DownloadDir "waifu2x.zip"
    Invoke-Checked curl.exe -L --fail -o $ZipFile "https://github.com/nihui/waifu2x-ncnn-vulkan/releases/download/$Waifu2xVersion/waifu2x-ncnn-vulkan-$Waifu2xVersion-windows.zip"
    Expand-Archive $ZipFile -DestinationPath $DownloadDir
    $Unzipped = Join-Path $DownloadDir "waifu2x-ncnn-vulkan-$Waifu2xVersion-windows"
    Remove-Item -Recurse -Force $Waifu2xDir -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $Waifu2xDir | Out-Null
    # The .exe needs the Vulkan loader DLL next to it on PCs without one.
    Copy-Item (Join-Path $Unzipped "*.exe"), (Join-Path $Unzipped "*.dll"), (Join-Path $Unzipped "LICENSE") $Waifu2xDir
    Copy-Item -Recurse (Join-Path $Unzipped "models-cunet"), (Join-Path $Unzipped "models-upconv_7_anime_style_art_rgb") $Waifu2xDir
    Remove-Item -Recurse -Force $DownloadDir
}

# 3. The small panels-only Magi model (built from the full model the first time; this downloads about 2 GB once). Loading it also builds it again when it's from an older version of Panelyze (missing parts Magi needs now), like build_mac_app.sh: the packaged app can't.
Push-Location $RepoDir
try {
    Invoke-Checked $Python -c "from panelyze import magi; magi.load_panels_magi_model()"
} finally { Pop-Location }

Assert-AppClosed
# 4. Package. pip is bundled for "Use my GPU" (see gpu_detection.py). "--icon" also gives Flet's window program (flet.exe) the Panelyze icon. "flet_web" (only used to run the app in a browser while developing) and coremltools (Mac only) are left out.
# transformers and pip are collected as plain .py files (see pyinstaller_hooks). torchvision is collected whole: version 0.29 names its compiled part "_C_stable.pyd", which PyInstaller's own torchvision hook misses ("operator torchvision::nms does not exist").
# "--onedir" (passed through to PyInstaller) makes a normal app folder, which opens much faster than a single .exe that has to unpack itself (torch alone is hundreds of MB) every time it's opened.
# "--splash" shows "assets/splash.png" (the icon, the name, the tagline, faint manga panels and "Starting...") the moment the app is clicked, until its window shows (gui.py closes it). The first launch after a download or a restart of the PC can take 10 seconds or more (Windows reads and scans the whole app folder); without it nothing showed, so people clicked again.
# Python's whole standard library goes in too: when pip builds a package that comes as source (AMD's "rocm", for "Use my GPU"), it runs Python scripts with the app (gpu_detection.run_python_script), which can use parts of it the app itself never imports. Packages get all their submodules. Windows-only, so Unix modules aren't listed; the GUI, tests and installers are left out.
$StdlibModules = & $Python -c "import sys, importlib.util as u; skip = {'tkinter', 'turtle', 'turtledemo', 'idlelib', 'test', 'ensurepip', 'venv', 'antigravity', 'this'}; print(chr(10).join(('--collect-submodules=' if u.find_spec(n).submodule_search_locations else '--hidden-import=') + n for n in sorted(sys.stdlib_module_names) if n not in skip and not n.startswith('_') and u.find_spec(n)))"
$StdlibArguments = $StdlibModules | ForEach-Object { "--pyinstaller-build-args=$_" }

# The installer (step 6) needs Inno Setup, free ("winget install JRSoftware.InnoSetup"); installed for this user or for everyone. Checked first, so a build of many minutes doesn't fail at the end.
$InnoSetup = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $InnoSetup) { throw "Inno Setup isn't installed, so the installer can't be made: run ""winget install JRSoftware.InnoSetup"", then build again." }
Remove-Item -Recurse -Force $PackDir, $AppDir, $SetupPath, (Join-Path $DistDir "Panelyze-Windows.zip") -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $PackDir | Out-Null
Push-Location $PackDir
try {
    Invoke-Checked (Join-Path $BuildVenvDir "Scripts\flet.exe") pack (Join-Path $RepoDir "gui.py") `
        --name Panelyze `
        --icon (Join-Path $RepoDir "assets\panelyze-icon.ico") `
        --product-name Panelyze `
        --file-description Panelyze `
        --product-version $AppVersion `
        --file-version "$AppVersion.0" `
        --company-name Panelyze `
        --copyright "MIT License" `
        --distpath $DistDir `
        --add-data "$RepoDir\magi_model;magi_model" `
        --add-data "$Waifu2xDir;waifu2x" `
        --add-data "$RepoDir\assets\fonts;assets\fonts" `
        --add-data "$RepoDir\assets\help;assets\help" `
        --add-data "$RepoDir\assets\panelyze-icon.ico;assets" `
        --pyinstaller-build-args=--onedir `
        "--pyinstaller-build-args=--splash=$RepoDir\assets\splash.png" `
        "--pyinstaller-build-args=--workpath=$PackDir\work" `
        "--pyinstaller-build-args=--specpath=$PackDir" `
        "--pyinstaller-build-args=--paths=$RepoDir" `
        "--pyinstaller-build-args=--additional-hooks-dir=$RepoDir\pyinstaller_hooks" `
        "--pyinstaller-build-args=--paths=$RepoDir\comix_downloader" `
        --pyinstaller-build-args=--collect-submodules=src `
        --pyinstaller-build-args=--collect-all=nodriver `
        --pyinstaller-build-args=--collect-all=pypdfium2 `
        --pyinstaller-build-args=--collect-all=pypdfium2_raw `
        --pyinstaller-build-args=--collect-data=spellchecker `
        --pyinstaller-build-args=--collect-data=pyphen `
        --pyinstaller-build-args=--collect-all=transformers `
        --pyinstaller-build-args=--collect-all=timm `
        --pyinstaller-build-args=--collect-all=torchvision `
        --pyinstaller-build-args=--collect-all=pulp `
        --pyinstaller-build-args=--collect-all=imageio_ffmpeg `
        --pyinstaller-build-args=--collect-all=azure.cognitiveservices.speech `
        --pyinstaller-build-args=--collect-all=mangadex_downloader `
        --pyinstaller-build-args=--collect-all=edge_tts `
        --pyinstaller-build-args=--collect-all=spandrel `
        --pyinstaller-build-args=--collect-all=anthropic `
        --pyinstaller-build-args=--collect-all=openai `
        --pyinstaller-build-args=--collect-all=keyring `
        --pyinstaller-build-args=--collect-all=win32ctypes `
        --pyinstaller-build-args=--collect-all=pip `
        --pyinstaller-build-args=--hidden-import=magi_model.modelling_magiv2 `
        --pyinstaller-build-args=--exclude-module=flet_web `
        --pyinstaller-build-args=--exclude-module=coremltools `
        @StdlibArguments `
        --yes
} finally { Pop-Location }

# 5. Check the built app really works before sharing it. It has no console, so its report is read from the log file. Stopped if it takes longer than 10 minutes.
Write-Host "Running the self-test on the built app (it's stopped if it takes longer than 10 minutes)..."
$ReportPath = Join-Path $env:LOCALAPPDATA "Panelyze\Logs\self-test.log"
Remove-Item $ReportPath -ErrorAction SilentlyContinue
$SelfTest = Start-Process -FilePath $AppExe -ArgumentList "--self-test" -PassThru
if (-not $SelfTest.WaitForExit(600000)) {
    $SelfTest.Kill()
    throw "The built app's self-test took longer than 10 minutes."
}
if (Test-Path $ReportPath) { Get-Content $ReportPath -Encoding UTF8 }
if ($SelfTest.ExitCode -ne 0) { throw "The built app failed its self-test (exit code $($SelfTest.ExitCode))." }

# 6. The installer.
Write-Host "Making the installer (a few minutes: it compresses 1.1 GB)..."
Invoke-Checked $InnoSetup /Q "/DAppVersion=$AppVersion" (Join-Path $RepoDir "windows_installer.iss")

$AppSize = (Get-ChildItem -Recurse -File $AppDir | Measure-Object -Sum Length).Sum
Write-Host ""
Write-Host ("Built: $AppDir ({0:N0} MB)" -f ($AppSize / 1MB))
Write-Host ("Installer to upload to GitHub Releases: $SetupPath ({0:N0} MB)" -f ((Get-Item $SetupPath).Length / 1MB))
