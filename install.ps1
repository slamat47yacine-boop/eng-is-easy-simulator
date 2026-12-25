$ErrorActionPreference = "Stop"
$appdata = [Environment]::GetFolderPath("LocalApplicationData")

$base = "https://github.com/slamat47yacine-boop/eng-is-easy-simulator/releases/download/v2.1.1-win-alpha"

$folder = "$appdata\Programs\ENG-is-easy\v2.1.1-win-alpha"
$exe = "$folder\ENG-is-easy.exe"

if (!(Test-Path $exe)) {
    if (Test-Path $folder) {
        throw "Incomplete installation exists. Review $folder first."
    }

    $temp = Join-Path $appdata ("ENG-" + [guid]::NewGuid())
    New-Item -ItemType Directory -Path $temp | Out-Null

    $zip = "$temp\ENG-is-easy-Windows-x64.zip"

    try {
        Invoke-WebRequest "$base/ENG-is-easy-Windows-x64.zip" -OutFile $zip -UseBasicParsing
        Invoke-WebRequest "$base/ENG-is-easy-Windows-x64.zip.sha256" -OutFile "$zip.sha256" -UseBasicParsing

        $expected = (Get-Content "$zip.sha256" -Raw).Trim()
        $actual = (Get-FileHash $zip -Algorithm SHA256).Hash

        if ($actual -ne $expected) {
            throw "Checksum verification failed."
        }

        Expand-Archive -Path $zip -DestinationPath "$temp\app"

        if (!(Test-Path "$temp\app\ENG-is-easy.exe")) {
            throw "Invalid application archive."
        }

        New-Item -ItemType Directory -Force (Split-Path $folder) | Out-Null
        Move-Item "$temp\app" $folder
    }
    finally {
        try { [IO.Directory]::Delete($temp, $true) } catch { Write-Warning "Temp folder not removed: $temp" }
    }
}

$desktop = [Environment]::GetFolderPath("DesktopDirectory")
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut("$desktop\ENG is easy.lnk")

$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $folder
$shortcut.IconLocation = "$exe,0"
$shortcut.Save()

Start-Process $exe
