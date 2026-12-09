# Builds Waymark.exe (Windows) and the download zip.
#
#   Right-click > "Run with PowerShell", or in PowerShell:
#     powershell -ExecutionPolicy Bypass -File build_exe.ps1
#
# Needs Python 3 on the build PC only (players don't need it). The first run
# makes a private build environment in .build-venv (PyInstaller, pystray,
# Pillow, segno); later runs reuse it. Output:
#     dist\Waymark.exe
#     dist\Waymark-PC-<version>.zip   (Waymark.exe + README.txt + Waymark-Android-*.apk)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$version = (Select-String -Path waymark_local.py -Pattern '^VERSION = "([^"]+)"').Matches[0].Groups[1].Value
Write-Host "Building Waymark $version"

$venv = Join-Path $PSScriptRoot ".build-venv"
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    $sysPy = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
    & $sysPy -m venv $venv
    if ($LASTEXITCODE) { throw "Could not create the build environment. Is Python 3 installed?" }
}
& $py -m pip install --disable-pip-version-check -q -r requirements-build.txt
if ($LASTEXITCODE) { throw "pip install failed" }

if (-not (Test-Path waymark.ico)) { & $py make_icon.py waymark.ico }

# The game add-on is bundled so Waymark.exe can install / update it.
$addon = Resolve-Path "$PSScriptRoot\..\addon\WaymarkTowardsForever" -ErrorAction SilentlyContinue
if (-not $addon -or -not (Test-Path "$addon\WaymarkTowardsForever.toc")) {
    throw "Add-on not found at ..\addon\WaymarkTowardsForever (keep source\addon next to source\pc-app)"
}

# Windows "Properties > Details" for the exe
$parts = ($version.Split(".") + @("0", "0", "0", "0"))[0..3] -join ", "
$versionInfo = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($parts), prodvers=($parts), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Waymark (unofficial, open source)'),
      StringStruct('FileDescription', 'Waymark towards Forever'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', 'Waymark'),
      StringStruct('LegalCopyright', 'MIT licence. Not affiliated with Blizzard Entertainment.'),
      StringStruct('OriginalFilename', 'Waymark.exe'),
      StringStruct('ProductName', 'Waymark towards Forever'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@
New-Item -ItemType Directory -Force build | Out-Null
Set-Content -Path build\version_info.txt -Value $versionInfo -Encoding UTF8

# Loading screen ("yours Forever.") while Waymark.exe starts. PyInstaller's splash
# needs tkinter in the build Python (the python.org installer includes it).
$splashArgs = @()
$hasTk = & $py -c "import importlib.util; print(1 if importlib.util.find_spec('tkinter') else 0)"
if ("$hasTk".Trim() -eq "1" -and (Test-Path "$PSScriptRoot\splash.png")) { $splashArgs = @("--splash", "$PSScriptRoot\splash.png") }
else { Write-Warning "No tkinter in the build Python: building without the start-up loading screen" }

& $py -m PyInstaller --noconfirm --clean --onefile --windowed @splashArgs `
    --name Waymark `
    --icon "$PSScriptRoot\waymark.ico" `
    --add-data "$PSScriptRoot\waymark.ico;." `
    --add-data "$addon;addon\WaymarkTowardsForever" `
    --version-file "$PSScriptRoot\build\version_info.txt" `
    --hidden-import pystray._win32 `
    --distpath dist --workpath build --specpath build `
    waymark_app.py
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$zip = "dist\Waymark-PC-$version.zip"
$stage = "build\zip\Waymark-PC-$version"
Remove-Item -Recurse -Force "build\zip" -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $stage | Out-Null
Copy-Item dist\Waymark.exe, README.txt $stage
# The Android app goes next to Waymark.exe (the PC serves it to phones at /app.apk).
$apk = @(Get-ChildItem "$PSScriptRoot\Waymark-Android-*.apk", "$PSScriptRoot\..\..\downloads\Waymark-Android-*.apk" -ErrorAction SilentlyContinue |
         Sort-Object LastWriteTime -Descending)[0]
if ($apk) { Copy-Item $apk.FullName $stage; Write-Host "Including $($apk.Name)" }
else { Write-Warning "No Waymark-Android-*.apk found (next to build_exe.ps1 or in ..\..\downloads); zip has no Android app" }
Remove-Item -Force $zip -ErrorAction SilentlyContinue
Compress-Archive -Path $stage -DestinationPath $zip
Write-Host ""
Write-Host "Done:"
Get-Item dist\Waymark.exe, $zip | Format-Table Name, @{n="MB"; e={[math]::Round($_.Length / 1MB, 1)}} -AutoSize
