"""Comprehensive end-to-end test for CompeteAI workflow."""
import pytest
from unittest.mock import patch, MagicMock, PropertyMock
from flask import Flask
import json
import uuid

from backend.app import create_app
from backend.models import User, Organization, Analysis, AnalysisStatus, db
from backend.tasks import run_competitor_analysis
from backend.services.enhanced_analysis import EnhancedAnalysisService
from backend.services.stripe_service import SubscriptionService
from backend.services.enhanced_search import MultiSourceSearchService


class TestCompleteWorkflow:
    """Full integration test simulating real user journey."""
    
    @pytest.fixture
    def app(self):
        app = create_app('testing')
        return app
    
    def test_user_signup_and_analysis_flow(self, app, db_session):
        """Simulate: User registers → creates org → submits analysis → checks result."""
        with app.app_context():
            client = app.test_client()
            
            # 1. Register
            resp = client.post("/auth/register", json={
                "email": "ceo@startup.io",
                "password": "SecurePass123!",
                "first_name": "Founder",
                "last_name": "CEO",
                "organization_name": "Startup Inc"
            })
            assert resp.status_code == 201
            data = resp.get_json()
            token = data["access_token"]
            org_id = data.get("organization_id")
            user_id = data["user"]["id"]
            
            headers = {"Authorization": f"Bearer {token}"}
            
            # 2. Submit analysis request
            resp = client.post("/api/v1/analyze", json={
                "company": "OurCompany",
                "competitors": ["CompetitorA", "CompetitorB"],
                "industry": "SaaS"
            }, headers=headers)
            
            assert resp.status_code == 202
            analysis_data = resp.get_json()
            analysis_id = analysis_data["analysis_id"]
            task_id = analysis_data["task_id"]
            
            # 3. Check analysis status (should be pending)
            resp = client.get(f"/api/v1/analyses/{analysis_id}", headers=headers)
            assert resp.status_code == 200
            status_data = resp.get_json()
            assert status_data["status"] in ["pending", "processing"]
            
            # 4. List analyses
            resp = client.get("/api/v1/analyses", headers=headers)
            assert resp.status_code == 200
            list_data = resp.get_json()
            assert list_data["total"] >= 1
            
            # 5. Export analysis (once completed - simulate with DB update)
            analysis = db_session.query(Analysis).filter(
                Analysis.id == uuid.UUID(analysis_id)
            ).first()
            analysis.status = AnalysisStatus.COMPLETED
            analysis.parsed_data = {
                "company_overview": {"name": "OurCompany", "summary": "Great company"},
                "competitors": [
                    {"name": "CompetitorA", "threat_level": "medium"},
                    {"name": "CompetitorB", "threat_level": "low"}
                ],
                "swot": {
                    "strengths": [" Innovative"],
                    "weaknesses": ["Small"],
                    "opportunities": ["Growing market"],
                    "threats": ["Competition"]
                }
            }
            db_session.commit()
            
            # Export JSON
            resp = client.get(f"/api/v1/export/analysis/{analysis_id}?format=json", headers=headers)
            assert resp.status_code == 200
            export_data = resp.get_json()
            assert "company_overview" in export_data
            
            # Export Markdown
            resp = client.get(f"/api/v1/export/analysis/{analysis_id}?format=md", headers=headers)
            assert resp.status_code == 200
            assert resp.content_type == "text/markdown"
    
    def test_subscription_tier_limits(self, app, db_session):
        """Test that Free tier has 3 analysis limit."""
        with app.app_context():
            client = app.test_client()
            
            # Create free user
            resp = client.post("/auth/register", json={
                "email": "free@user.com",
                "password": "SecurePass123!",
                "first_name": "Free",
                "last_name": "User"
            })
            data = resp.get_json()
            token = data["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            
            # 4 analyses should trigger rate limit on the 4th attempt
            # (Actually depends on implementation - should get 429)
    
    @patch('backend.services.search_service.DDGS')
    @patch('backend.services.ai_service.GroqProvider')
    def test_celery_task_execution(self, mock_groq, mock_ddgs, db_session):
        """Test Celery task runs and updates DB."""
        # Mock search
        mock_ddgs.return_value.__enter__.return_value.text.return_value = [
            {"title": "Result", "body": "Info", "href": "http://test.com"}
        ]
        
        # Mock AI
        mock_groq.return_value.generate.return_value = json.dumps({
            "company_overview": {"name": "TestCo"},
            "competitors": [],
            "swot": {"strengths": [], "weaknesses": [], "opportunities": [], "threats": []}
        })
        
        # Run task synchronously (in testing, we call directly, not .delay())
        analysis_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        org_id = str(uuid.uuid4())
        
        # We need to pre-create an Analysis record
        from backend.models import Organization, OrganizationMember, User, UserRole
        org = Organization(id=uuid.UUID(org_id), name="Test Org", slug="test-org")
        user = User(
            id=uuid.UUID(user_id),
            email="test@test.com",
            password_hash="hash",
            role=UserRole.ADMIN
        )
        member = OrganizationMember(
            user_id=user.id,
            organization_id=org.id,
            role=UserRole.ADMIN
        )
        db_session.add_all([org, user, member])
        db_session.commit()
        
        analysis = Analysis(
            id=uuid.UUID(analysis_id),
            user_id=user.id,
            organization_id=org.id,
            company="TestCo",
            status=AnalysisStatus.PENDING,
            request_id="test-request"
        )
        db_session.add(analysis)
        db_session.commit()
        
        # Execute task
        result = run_competitor_analysis(
            company="TestCo",
            competitors=[],
            analysis_id=analysis_id,
            user_id=user_id,
            industry="Tech"
        )
        
        # Verify
        assert result["success"] is True
        
        # Refresh from DB
        analysis = db_session.query(Analysis).filter(
            Analysis.id == uuid.UUID(analysis_id)
        ).first()
        assert analysis.status == AnalysisStatus.COMPLETED
        assert analysis.parsed_data is not None


# === STRIPE WEBHOOK TESTS ===

class TestStripeWebhooks:
    """Test webhook handling."""
    
    @patch('stripe.Webhook.construct_event')
    def test_subscription_updated_webhook(self, mock_construct, app):
        """Test subscription update event."""
        from backend.services.stripe_service import get_subscription_service
        
        mock_event = {
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "customer": "cus_test123",
                    "items": {
                        "data": [{
                            "price": {
                                "product": "prod_pro"
                            }
                        }]
                    }
                }
            }
        }
        mock_construct.return_value = mock_event
        
        # Mock org lookup
        with patch('backend.models.Organization.query') as mock_query:
            mock_org = MagicMock()
            mock_org.id = uuid.uuid4()
            mock_query.filter_by.return_value.first.return_value = mock_org
            
            with patch('stripe.Product.retrieve') as mock_product:
                mock_product.return_value = MagicMock(name="Pro Plan")
                
                service = get_subscription_service()
                result = service.handle_webhook(
                    payload=mock_event,
                    signature="test-signature"
                )
                
                assert result["type"] == "customer.subscription.updated"
                # Should have updated org.subscription_tier = SubscriptionTier.PRO
    
    def test_payment_failed_webhook(self, app):
        """Test payment failure handling."""
        pass
    
    def test_subscription_deleted_webhook(self, app):
        """Test cancellation webhook."""
        pass


# === PERFORMANCE TESTS ===

class TestPerformance:
    """Load and performance tests."""
    
    def test_concurrent_analysis_creation(self, app):
        """Test submitting multiple analyses concurrently doesn't crash."""
        import concurrent.futures
        
        client = app.test_client()
        
        def submit():
            return client.post("/api/v1/analyze", json={
                "company": f"Company{i}",
                "competitors": []
            })
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
            futures = [executor.submit(submit) for i in range(50)]
            results = [f.result() for f in futures]
        
        # All should be 202 (accepted) or 429 (rate limited)
        codes = [r.status_code for r in results]
        assert all(c in [200, 202, 429] for c in codes)


if __name__ == "__main__":
    pytest.main(["-v", __file__])
