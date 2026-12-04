param(
    [string]$BaseUrl = 'http://127.0.0.1:8000',
    [string]$DocumentId = '84ccdc34-c7b8-4308-bb76-4349dcd2f5ce',
    [string]$ExistingConversationId
)

$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$OutputEncoding = [Console]::OutputEncoding
$email = Read-Host 'Account email'
$securePassword = Read-Host 'Account password' -AsSecureString
$credential = New-Object System.Net.NetworkCredential('', $securePassword)
$plainPassword = $credential.Password
$script:headers = @{}
$script:failCount = 0
$script:fallbackCount = 0

function Invoke-Utf8Json([string]$Method, [string]$Path, [object]$Body) {
    $request = @{ Method = $Method; Uri = "$BaseUrl$Path"; Headers = $script:headers; UseBasicParsing = $true }
    if ($Method -eq 'POST') {
        $json = ConvertTo-Json -InputObject $Body -Depth 10 -Compress
        $request.ContentType = 'application/json; charset=utf-8'
        $request.Body = [System.Text.Encoding]::UTF8.GetBytes($json)
    }
    $response = Invoke-WebRequest @request
    $buffer = New-Object System.IO.MemoryStream
    $response.RawContentStream.Position = 0
    $response.RawContentStream.CopyTo($buffer)
    $decoded = [System.Text.Encoding]::UTF8.GetString($buffer.ToArray())
    return ConvertFrom-Json -InputObject $decoded
}

function Write-Result([string]$Label, [string]$Status, [string]$Detail) {
    Write-Host "$Status $Label - $Detail"
    if ($Status -eq 'FAIL') { $script:failCount++ }
    if ($Status -eq 'FALLBACK') { $script:fallbackCount++ }
}

function Test-Chat([string]$Label, [object]$Result, [string[]]$RequiredWords, [string]$RequiredFile, [int]$RequiredPage = 0) {
    $message = $Result.assistant_message
    $answer = [string]$message.content
    $citations = @($message.citations)
    $hasWords = $true
    foreach ($word in $RequiredWords) {
        if ($answer.IndexOf($word, [System.StringComparison]::OrdinalIgnoreCase) -lt 0) { $hasWords = $false }
    }
    $hasSource = @($citations | Where-Object {
        ($RequiredFile -eq '' -or $_.filename -eq $RequiredFile) -and
        ($RequiredPage -eq 0 -or $_.page -eq $RequiredPage) -and
        ($RequiredFile -ne '' -or $_.document_id -eq $DocumentId)
    }).Count -gt 0
    $isFallback = $answer.StartsWith('Trích xuất từ tài liệu (Gemini tạm thời không khả dụng):')
    if (-not $hasWords -or -not $hasSource) {
        Write-Result $Label 'FAIL' "Expected words/source missing; citations=$($citations.Count)"
    } elseif ($isFallback) {
        Write-Result $Label 'FALLBACK' "Evidence verified; Gemini unavailable; citations=$($citations.Count)"
    } else {
        Write-Result $Label 'PASS' "Answer and source verified; citations=$($citations.Count)"
    }
    Write-Host "  Conversation: $($Result.conversation.id)"
    Write-Host "  Answer: $answer"
    foreach ($citation in $citations) {
        Write-Host "  Citation: [$($citation.citation_id)] $($citation.filename) page=$($citation.page)"
    }
}

try {
    $login = Invoke-Utf8Json 'POST' '/api/auth/login' @{ email = $email; password = $plainPassword }
    $script:headers = @{ Authorization = "Bearer $($login.access_token)" }
    $plainPassword = $null
    $credential = $null

    if ($ExistingConversationId) {
        $old = Invoke-Utf8Json 'GET' "/api/conversations/$ExistingConversationId" $null
        $oldMessages = @($old.messages)
        $cited = @($oldMessages | Where-Object { @($_.citations).Count -gt 0 })
        if ($old.conversation.id -eq $ExistingConversationId -and $oldMessages.Count -ge 2 -and $cited.Count -gt 0) {
            Write-Result 'Persistence after restart' 'PASS' "messages=$($oldMessages.Count), cited_messages=$($cited.Count)"
        } else {
            Write-Result 'Persistence after restart' 'FAIL' 'Conversation or citations missing'
        }
    }

    $pdf = Invoke-Utf8Json 'POST' '/api/conversations/chat' @{ question = 'Theo tài liệu, hãy liệt kê các hệ quản trị cơ sở dữ liệu quan hệ.'; document_ids = @($DocumentId) }
    Test-Chat 'PDF question' $pdf @('MySQL', 'PostgreSQL', 'SQLite', 'Microsoft SQL Server', 'Oracle Database') '' 35
    $follow = Invoke-Utf8Json 'POST' '/api/conversations/chat' @{ question = 'Trong danh sách trên có những hệ quản trị nào?'; document_ids = @($DocumentId); conversation_id = $pdf.conversation.id }
    Test-Chat 'Follow-up' $follow @('MySQL', 'PostgreSQL', 'SQLite') ''
    if ($follow.conversation.id -ne $pdf.conversation.id) { Write-Result 'Follow-up conversation' 'FAIL' 'Conversation ID changed' }

    $guide = Invoke-Utf8Json 'POST' '/api/conversations/chat' @{ question = 'Rô AI là gì?'; document_ids = @() }
    Test-Chat 'Built-in guide' $guide @('Rô AI') 'ro_ai_user_guide.md'
    $help = Invoke-Utf8Json 'POST' '/api/conversations/chat' @{ question = 'Rô AI hỗ trợ những định dạng tài liệu nào và dung lượng tối đa bao nhiêu?'; document_ids = @() }
    Test-Chat 'System help' $help @('PDF', 'DOCX', 'TXT', '100 MiB') 'ro_ai_user_guide.md'

    $calc = Invoke-Utf8Json 'POST' '/api/conversations/chat' @{ question = 'Tính 1250000 * 12%'; document_ids = @() }
    if ($calc.assistant_message.content -eq 'Kết quả số học đã xác minh: 150000') {
        Write-Result 'Calculator' 'PASS' '150000'
    } else {
        Write-Result 'Calculator' 'FAIL' ([string]$calc.assistant_message.content)
    }

    $history = Invoke-Utf8Json 'GET' "/api/conversations/$($pdf.conversation.id)" $null
    if (@($history.messages).Count -eq 4 -and @($history.messages | Where-Object { @($_.citations).Count -gt 0 }).Count -ge 1) {
        Write-Result 'Current conversation history' 'PASS' 'Four messages and stored citations'
    } else {
        Write-Result 'Current conversation history' 'FAIL' 'Messages or citations missing'
    }
    Write-Host "RESTART_CHECK_ID=$($pdf.conversation.id)"
    Write-Host "SUMMARY failures=$script:failCount fallback=$script:fallbackCount"
    if ($script:failCount -gt 0) { exit 1 }
    if ($script:fallbackCount -gt 0) { exit 2 }
} catch {
    Write-Result 'HTTP verification' 'FAIL' $_.Exception.GetType().Name
    exit 1
} finally {
    $plainPassword = $null
    $securePassword = $null
}
