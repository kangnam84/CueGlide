param([string]$Python='python',[string]$Output="$PSScriptRoot/../../.lab/package-check/output",[string]$EmbedZip)
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
if(Test-Path $Output){throw 'Output must be a new directory'}
$version=& $Python -c 'import platform; print(platform.python_version())'
if($LASTEXITCODE -ne 0 -or $version -ne '3.13.14'){throw 'Python 3.13.14 x64 with Tk, setuptools>=77 and wheel required'}
$base=& $Python -c 'import sys; print(sys.base_prefix)'
New-Item -ItemType Directory -Force $Output | Out-Null
$Output=(Resolve-Path $Output).Path
if(!$EmbedZip){$EmbedZip="$Output/python.zip"; Invoke-WebRequest 'https://www.python.org/ftp/python/3.13.14/python-3.13.14-embed-amd64.zip' -OutFile $EmbedZip}
if((Get-FileHash $EmbedZip -Algorithm SHA256).Hash -ne '90B4E5B9898B72D744650524BFF92377C367F44BD5FBD09E3148656C080AD907'){throw 'Python SHA256 mismatch'}
$app="$Output/app"
Expand-Archive $EmbedZip $app
New-Item -ItemType Directory -Force "$app/Lib/site-packages","$Output/wheels","$Output/source" | Out-Null
# Build in staging so setuptools cannot modify the shared source tree.
foreach($name in @('cueglide','third_party','pyproject.toml','README.md','LICENSE','NOTICE')) {
 Copy-Item -LiteralPath "$root/$name" -Destination "$Output/source/$name" -Recurse
}
& $Python -m pip wheel --no-deps --no-build-isolation --no-index "$Output/source" --wheel-dir "$Output/wheels"
if($LASTEXITCODE -ne 0){throw 'Offline wheel build failed'}
$wheel=@(Get-ChildItem "$Output/wheels/cueglide-*.whl")
if($wheel.Count -ne 1){throw 'Expected one wheel'}
& $Python -c 'import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])' $wheel[0].FullName "$app/Lib/site-packages"
if($LASTEXITCODE -ne 0){throw 'Wheel extraction failed'}
& $Python -m pip install --disable-pip-version-check --no-compile --only-binary=:all: --index-url https://pypi.org/simple --target "$app/Lib/site-packages" 'uiautomation==2.0.29' 'comtypes==1.5.0'
if($LASTEXITCODE -ne 0){throw 'Runtime dependency installation failed'}
Copy-Item "$base/Lib/tkinter" "$app/Lib" -Recurse
Copy-Item "$base/tcl" $app -Recurse
foreach($name in @('_tkinter.pyd','tcl86t.dll','tk86t.dll','zlib1.dll')){Copy-Item -LiteralPath "$base/DLLs/$name" -Destination $app}
"python313.zip`n.`nLib`nLib/site-packages`nimport site" | Set-Content "$app/python313._pth" -Encoding ascii
'@echo off', 'set "TCL_LIBRARY=%~dp0tcl\tcl8.6"', 'set "TK_LIBRARY=%~dp0tcl\tk8.6"', '"%~dp0pythonw.exe" -m cueglide.hud' | Set-Content "$app/Dokkaebi.cmd" -Encoding ascii
Get-ChildItem $app -Recurse -File -Filter '*.local.*' | ForEach-Object {throw "Forbidden local file: $($_.FullName)"}
& "$app/python.exe" -B -c 'import tkinter,uiautomation,comtypes,importlib.util; assert importlib.util.find_spec("cueglide.hud"); print("runtime imports OK")'
if($LASTEXITCODE -ne 0){throw 'Runtime smoke failed'}
Copy-Item "$root/docs/install.md" "$app/INSTALL.md"
$size=(Get-ChildItem $app -Recurse -File | Measure-Object Length -Sum).Sum
if($size -ge 40000000){throw "Payload exceeds 40 MB budget: $size bytes"}
Write-Output "Payload bytes: $size"
Get-ChildItem $app -Recurse -File | Get-FileHash -Algorithm SHA256 | Select-Object Hash,@{n='Path';e={$_.Path.Substring($app.Length+1)}} | ConvertTo-Json | Set-Content "$Output/manifest.json"
Write-Output "Payload ready: $app"



