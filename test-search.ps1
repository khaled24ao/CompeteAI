# Test Search Service directly
Write-Host "=== Testing Search Service ===" -ForegroundColor Cyan

$pythonCode = @"
import sys
sys.path.insert(0, '.')
from backend.services.search_service import get_search_service

search = get_search_service()
results = search.search_company('Jasper AI')
print('RESULTS:', results)
"@

python -c $pythonCode