param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$Message
)

$ErrorActionPreference = 'Stop'
$configPath = Join-Path $PSScriptRoot 'telegram-config.json'

if (-not (Test-Path -LiteralPath $configPath)) {
    throw 'Telegram configuration is missing. Run setup-telegram.ps1 first.'
}

$config = Get-Content -Raw -LiteralPath $configPath | ConvertFrom-Json
$secureToken = ConvertTo-SecureString $config.encrypted_token
$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)

try {
    $plainToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
    $response = Invoke-RestMethod `
        -Method Post `
        -Uri "https://api.telegram.org/bot$plainToken/sendMessage" `
        -Body @{
            chat_id                  = $config.chat_id
            text                     = $Message
            disable_web_page_preview = 'true'
        }

    if (-not $response.ok) {
        throw 'Telegram did not accept the alert message.'
    }

    Write-Output "Telegram alert delivered to @$($config.bot_username)."
}
finally {
    if ($tokenPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
    }
    $plainToken = $null
}

