# Test 1: Check Status
Write-Host "=== Test 1: Status ===" -ForegroundColor Cyan
try {
    $status = Invoke-RestMethod -Uri "http://localhost:5000/api/v1/analyze/status" -Method Get
    $status | ConvertTo-Json
} catch {
    Write-Host "ERROR: $_" -ForegroundColor Red
}

# Test 2: Analyze
Write-Host "`n=== Test 2: Analyze ===" -ForegroundColor Cyan
$body = @{
    company = "Nexus AI"
    competitors = @("Jasper AI", "Copy.ai", "Notion AI", "ChatGPT")
} | ConvertTo-Json -Depth 3

try {
    $result = Invoke-RestMethod -Uri "http://localhost:5000/api/v1/analyze" -Method Post -Body $body -ContentType "application/json"
    $result | ConvertTo-Json -Depth 10
} catch {
    Write-Host "ERROR: $_" -ForegroundColor Red
}