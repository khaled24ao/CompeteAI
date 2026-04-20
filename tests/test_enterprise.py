import pytest
import json
from unittest.mock import patch, MagicMock
from app import create_app
from backend.models import Analysis, AnalysisStatus

@pytest.fixture
def app():
    app = create_app('testing')
    app.config.update({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
    })
    return app

@pytest.fixture
def client(app):
    return app.test_client()

def test_health_check(client):
    """Test the enterprise health check endpoint."""
    response = client.get('/api/v1/analyze/status')
    assert response.status_code == 200
    data = json.loads(response.data)
    assert data['success'] is True
    assert 'diagnostics' in data['data']

@patch('backend.tasks.run_competitor_analysis.delay')
def test_start_analysis(mock_delay, client):
    """Test starting a new analysis (Mocked Celery)."""
    mock_delay.return_value = MagicMock(id="test-task-id")
    
    payload = {
        "company": "TestCompany",
        "competitors": ["Comp1", "Comp2"],
        "industry": "Tech"
    }
    
    response = client.post(
        '/api/v1/analyze',
        data=json.dumps(payload),
        content_type='application/json'
    )
    
    assert response.status_code == 200
    data = json.loads(response.data)
    assert 'analysis' in data['data']

def test_invalid_analysis_request(client):
    """Test validation of analysis request."""
    # Missing company
    payload = {"competitors": ["Comp1"]}
    response = client.post(
        '/api/v1/analyze',
        data=json.dumps(payload),
        content_type='application/json'
    )
    assert response.status_code == 400
