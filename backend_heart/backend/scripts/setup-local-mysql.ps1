$ErrorActionPreference = 'Stop'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$mysqlExe = 'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe'
$secretPath = Join-Path $backend 'data\mysql-local-app.pwd'
$statusPath = Join-Path $backend 'data\mysql-local-setup.status'
if (-not (Test-Path -LiteralPath $mysqlExe)) { throw 'MySQL 8.4 client was not found.' }

Write-Host 'Setting up the local songbo MySQL database.' -ForegroundColor Cyan
Write-Host 'Enter the root password set in MySQL Configurator. Input is hidden.'
$rootSecure = Read-Host -AsSecureString
$rootPtr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($rootSecure)
try { $rootPlain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($rootPtr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($rootPtr) }
if (-not $rootPlain) { throw 'No password was entered.' }

$randomBytes = New-Object byte[] 32
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($randomBytes) }
finally { $rng.Dispose() }
$appPassword = [Convert]::ToBase64String($randomBytes)
$statements = @('CREATE DATABASE IF NOT EXISTS songbo CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;')
foreach ($hostName in @('127.0.0.1', 'localhost')) {
    $statements += "CREATE USER IF NOT EXISTS 'songbo_app'@'$hostName' IDENTIFIED BY '$appPassword';"
    $statements += "ALTER USER 'songbo_app'@'$hostName' IDENTIFIED BY '$appPassword';"
    $statements += "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX ON songbo.* TO 'songbo_app'@'$hostName';"
}
try {
    $env:MYSQL_PWD = $rootPlain
    $statements -join "`n" | & $mysqlExe --protocol=TCP --host=127.0.0.1 --port=3306 --user=root --batch
    if ($LASTEXITCODE -ne 0) { throw 'Root login or database creation failed. Check the password and MySQL84 service.' }
    $env:MYSQL_PWD = $appPassword
    $result = & $mysqlExe --protocol=TCP --host=127.0.0.1 --port=3306 --user=songbo_app --database=songbo --batch --skip-column-names --execute='SELECT 1'
    if ($LASTEXITCODE -ne 0 -or $result -notcontains '1') { throw 'Application user login check failed.' }
    Add-Type -AssemblyName System.Security
    $plainBytes = [Text.Encoding]::UTF8.GetBytes($appPassword)
    $protectedBytes = [Security.Cryptography.ProtectedData]::Protect($plainBytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    [Convert]::ToBase64String($protectedBytes) | Set-Content -LiteralPath $secretPath -Encoding Ascii
    Set-Content -LiteralPath $statusPath -Value 'success'
    Write-Host 'SUCCESS: songbo database and application user are ready.' -ForegroundColor Green
    Write-Host 'The application password is encrypted for this Windows user.' -ForegroundColor Green
    Write-Host 'You can close this window.' -ForegroundColor Green
}
finally {
    Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue
    $rootPlain = $null
    $appPassword = $null
}
