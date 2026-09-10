$ErrorActionPreference = 'Stop'

$configPath = Join-Path $PSScriptRoot 'telegram-config.json'

Write-Host 'Telegram IPO alert setup' -ForegroundColor Cyan
Write-Host 'Paste the bot token from BotFather into the hidden prompt.'
$secureToken = Read-Host 'Bot token' -AsSecureString

$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try {
    $plainToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)

    $botInfo = Invoke-RestMethod `
        -Method Post `
        -Uri "https://api.telegram.org/bot$plainToken/getMe"

    if (-not $botInfo.ok) {
        throw 'Telegram did not accept the bot token.'
    }

    $updates = Invoke-RestMethod `
        -Method Post `
        -Uri "https://api.telegram.org/bot$plainToken/getUpdates" `
        -Body @{ limit = 100; timeout = 0 }

    $chat = $updates.result |
        Where-Object { $_.message.chat.type -eq 'private' } |
        Select-Object -Last 1 -ExpandProperty message |
        Select-Object -ExpandProperty chat

    if (-not $chat) {
        throw 'No private chat was found. Open your bot in Telegram, press Start, send hello, and run this setup again.'
    }

    $config = [ordered]@{
        bot_username    = $botInfo.result.username
        chat_id         = [string]$chat.id
        encrypted_token = ConvertFrom-SecureString $secureToken
    }
    $config | ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding UTF8

    $testMessage = 'Telegram IPO alerts are connected. Future qualifying alerts can be delivered here.'
    $sent = Invoke-RestMethod `
        -Method Post `
        -Uri "https://api.telegram.org/bot$plainToken/sendMessage" `
        -Body @{ chat_id = $chat.id; text = $testMessage }

    if (-not $sent.ok) {
        throw 'The bot was connected, but Telegram did not accept the test message.'
    }

    Write-Host "Connected @$($botInfo.result.username)." -ForegroundColor Green
    Write-Host "Encrypted configuration saved to $configPath"
    Write-Host 'Check Telegram for the test message.'
}
finally {
    if ($tokenPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
    }
    $plainToken = $null
}

