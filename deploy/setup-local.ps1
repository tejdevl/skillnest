$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$secretDirectory = Join-Path $PSScriptRoot 'secrets'
$tlsDirectory = Join-Path $PSScriptRoot 'tls'
$backupDirectory = Join-Path $PSScriptRoot 'backups'
New-Item -ItemType Directory -Force $secretDirectory, $tlsDirectory, $backupDirectory | Out-Null
$envPath = Join-Path $project '.env.deploy'
if (!(Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '.env.example') -Destination $envPath
}
$generator = [Security.Cryptography.RandomNumberGenerator]::Create()
try {
    foreach ($name in @('django-key', 'bootstrap-password', 'migrator-password', 'runtime-password')) {
        $target = Join-Path $secretDirectory $name
        if (!(Test-Path -LiteralPath $target)) {
            $bytes = New-Object byte[] 48
            $generator.GetBytes($bytes)
            [IO.File]::WriteAllText($target, [Convert]::ToBase64String($bytes), [Text.UTF8Encoding]::new($false))
        }
    }
} finally {
    $generator.Dispose()
}
$cert = Join-Path $tlsDirectory 'fullchain.pem'
$key = Join-Path $tlsDirectory 'privkey.pem'
if ((Test-Path -LiteralPath $cert) -ne (Test-Path -LiteralPath $key)) {
    throw 'Both TLS files must be present together. Restore or replace the pair before continuing.'
}
if (!(Test-Path -LiteralPath $cert)) {
    $openssl = (Get-Command openssl.exe -ErrorAction SilentlyContinue).Source
    if (!$openssl) {
        $openssl = 'C:/Program Files/Git/usr/bin/openssl.exe'
    }
    if (!(Test-Path -LiteralPath $openssl)) {
        throw 'Install OpenSSL or Git for Windows to generate a localhost certificate.'
    }
    & $openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 14 -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost' -keyout $key -out $cert
    if ($LASTEXITCODE -ne 0) { throw 'OpenSSL could not generate the localhost certificate.' }
}
Write-Output 'Local Compose configuration, secret files, and localhost certificate are ready.'
