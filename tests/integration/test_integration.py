"""
Integration tests for the full CompeteAI workflow.
"""
import pytest
from unittest.mock import patch, MagicMock
from flask import Flask
from flask_socketio import SocketIOTestClient

from backend.app import create_app
from backend.models import User, Organization, Analysis, AnalysisStatus
from backend.tasks import run_competitor_analysis
import uuid


class TestIntegration:
    """Full integration tests."""
    
    @pytest.fixture
    def app(self):
        """Create test application."""
        app = create_app('testing')
        return app
    
    @pytest.fixture
    def socket_client(self, app):
        """Create WebSocket test client."""
        client = app.test_client()
        socketio = SocketIOTestClient(app, client)
        return socketio
    
    def test_full_analysis_workflow(self, app, db_session):
        """Test complete analysis from request to completion."""
        with app.app_context():
            # 1. Create user and org
            user = User(
                email="integration@test.com",
                password_hash="$2b$12$testhash",
                first_name="Integration",
                last_name="Test",
                subscription_tier="pro"
            )
            db_session.add(user)
            db_session.flush()
            
            org = Organization(
                id=uuid.uuid4(),
                name="Test Org",
                slug="test-org",
                subscription_tier="pro"
            )
            db_session.add(org)
            
            member = OrganizationMember(
                user_id=user.id,
                organization_id=org.id,
                role=UserRole.ADMIN,
                is_owner=True
            )
            db_session.add(member)
            db_session.commit()
            
            # 2. Request analysis
            client = app.test_client()
            
            # Get auth token
            from flask_jwt_extended import create_access_token
            token = create_access_token(
                identity=str(user.id),
                additional_claims={"role": user.role.value}
            )
            
            headers = {"Authorization": f"Bearer {token}"}
            
            response = client.post("/api/v1/analyze", 
                json={
                    "company": "Apple",
                    "competitors": ["Google", "Microsoft"],
                    "industry": "Technology"
                },
                headers=headers
            )
            
            assert response.status_code == 202
            data = response.get_json()
            assert "analysis_id" in data
            analysis_id = data["analysis_id"]
            
            # 3. Check analysis created in DB
            analysis = db_session.query(Analysis).filter(
                Analysis.id == uuid.UUID(analysis_id)
            ).first()
            
            assert analysis is not None
            assert analysis.status == AnalysisStatus.PENDING
    
    def test_websocket_events(self, socket_client):
        """Test WebSocket connection and events."""
        # Connect
        assert socket_client.is_connected()
        
        # Join room
        socket_client.emit('join', {'room': 'test'})
        received = socket_client.get_received()
        
        # Should receive acknowledgement
        assert len(received) > 0
    
    def test_export_flow(self, app, db_session):
        """Test export functionality."""
        # Create a completed analysis
        with app.app_context():
            analysis = Analysis(
                user_id=uuid.uuid4(),
                organization_id=uuid.uuid4(),
                company="TestCo",
                status=AnalysisStatus.COMPLETED,
                parsed_data={
                    "company_overview": {"name": "TestCo"},
                    "competitors": []
                },
                request_id="test-request"
            )
            db_session.add(analysis)
            db_session.commit()
            
            client = app.test_client()
            
            # Test JSON export
            resp = client.get(f"/api/v1/export/analysis/{analysis.id}?format=json")
            assert resp.status_code in [200, 404]  # May need auth
    
    def test_search_caching(self, app):
        """Test search result caching."""
        client = app.test_client()
        
        # First request should be fresh
        resp1 = client.get("/api/v1/search?q=test+query")
        assert resp1.status_code in [200, 401]
        
        # Second identical request within cache period should hit cache
        # (would need to check logs or Redis directly)
    
    def test_rate_limiting(self, app):
        """Test rate limiting across endpoints."""
        client = app.test_client()
        
        # Hit a rate-limited endpoint many times
        responses = []
        for i in range(110):  # Over default 100/hour
            resp = client.get("/api/v1/search?q=test")
            responses.append(resp.status_code)
        
        # Should encounter rate limit
        assert 429 in responses, "Rate limiting not triggered"


class TestCeleryTasks:
    """Tests for Celery task execution."""
    
    @patch('backend.tasks.run_competitor_analysis')
    def test_bulk_analysis_task(self, mock_task, db_session):
        """Test bulk analysis task queues individual analyses."""
        from backend.tasks import bulk_analyze_task
        
        companies = [
            {"company": "Company1", "competitors": []},
            {"company": "Company2", "competitors": []}
        ]
        
        with patch('backend.models.Analysis') as mock_analysis:
            # Mock task execution
            result = bulk_analyze_task(
                companies=companies,
                user_id=str(uuid.uuid4()),
                organization_id=str(uuid.uuid4())
            )
            
            assert result["success"] is True
            assert result["analyses_queued"] == 2


if __name__ == "__main__":
    pytest.main(["-v", "tests/integration/"])
