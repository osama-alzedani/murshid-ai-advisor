# Install the official Python 3.12.10 build from python.org for the current user (no admin needed).
. (Join-Path $PSScriptRoot "common.ps1")
Start-Transcript -Path (Join-Path $logs "install_python.log") -Force | Out-Null
$ver = "3.12.10"
$target = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
if (Test-Path $target) {
    Write-Output "PYTHON_ALREADY_INSTALLED $target"
} else {
    $url = "https://www.python.org/ftp/python/$ver/python-$ver-amd64.exe"
    $exe = Join-Path $env:TEMP "python-$ver-amd64.exe"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = "SilentlyContinue"
    Write-Output "Downloading $url"
    Invoke-WebRequest -Uri $url -OutFile $exe -UseBasicParsing
    Write-Output ("Downloaded {0:N1} MB" -f ((Get-Item $exe).Length / 1MB))
    $sig = Get-AuthenticodeSignature $exe
    Write-Output "Signature: $($sig.Status) / $($sig.SignerCertificate.Subject)"
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        Write-Output "SIGNATURE_CHECK_FAILED"
        Stop-Transcript | Out-Null
        exit 1
    }
    $installArgs = @("/quiet", "InstallAllUsers=0", "PrependPath=1", "Include_test=0",
                     "Include_launcher=1", "InstallLauncherAllUsers=0", "Shortcuts=1")
    $p = Start-Process -FilePath $exe -ArgumentList $installArgs -Wait -PassThru
    Write-Output "Installer exit code $($p.ExitCode)"
}
if (Test-Path $target) { Write-Output "PYTHON_OK $(& $target --version 2>&1) $target" } else { Write-Output "PYTHON_INSTALL_FAILED" }
Write-Output "INSTALL_PYTHON_DONE"
Stop-Transcript | Out-Null
