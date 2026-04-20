"""
Tests for Stripe subscription service.
"""
import pytest
from unittest.mock import patch, MagicMock, call
from datetime import datetime, timedelta

from backend.services.stripe_service import (
    SubscriptionService,
    SubscriptionPlan,
    BillingError,
    PLANS
)
from backend.models import SubscriptionTier


class TestStripeService:
    """Tests for Stripe billing service."""
    
    @pytest.fixture
    def stripe_service(self):
        """Create subscription service with mocked Stripe."""
        with patch('stripe'):
            return SubscriptionService()
    
    def test_plans_defined(self, stripe_service):
        """Test all subscription tiers have plans."""
        expected_tiers = [
            SubscriptionTier.FREE,
            SubscriptionTier.STARTER,
            SubscriptionTier.PRO,
            SubscriptionTier.ENTERPRISE
        ]
        
        for tier in expected_tiers:
            assert tier in stripe_service.plans
    
    def test_free_plan_zero_cost(self, stripe_service):
        """Test free plan has zero cost."""
        free_plan = stripe_service.plans[SubscriptionTier.FREE]
        assert free_plan.price_monthly == 0
        assert free_plan.price_yearly == 0
    
    def test_starter_plan_has_features(self, stripe_service):
        """Test Starter tier includes expected features."""
        starter = stripe_service.plans[SubscriptionTier.STARTER]
        assert "50 analyses per month" in starter.features
        assert starter.limits["analyses_per_month"] == 50
        assert starter.price_monthly == 2900  # $29
    
    def test_create_customer_success(self, stripe_service):
        """Test successful customer creation."""
        mock_org = MagicMock()
        mock_org.id = "test-org-id"
        mock_org.slug = "test-org"
        
        with patch('stripe.Customer.create') as mock_create:
            mock_customer = MagicMock()
            mock_customer.id = "cus_test123"
            mock_create.return_value = mock_customer
            
            customer_id = stripe_service.create_customer(mock_org, "test@example.com")
            
            assert customer_id == "cus_test123"
            mock_create.assert_called_once()
            # Check customer metadata includes org_id
            call_kwargs = mock_create.call_args[1]
            assert "metadata" in call_kwargs
    
    def test_create_customer_stripe_error(self, stripe_service):
        """Test customer creation handles Stripe errors."""
        mock_org = MagicMock()
        
        with patch('stripe.Customer.create') as mock_create:
            from stripe.error import StripeError
            mock_create.side_effect = StripeError("API error")
            
            with pytest.raises(BillingError):
                stripe_service.create_customer(mock_org, "test@example.com")
    
    def test_create_checkout_session(self, stripe_service):
        """Test checkout session creation."""
        with patch('stripe.checkout.Session.create') as mock_session:
            mock_session_obj = MagicMock()
            mock_session_obj.id = "sess_test123"
            mock_session_obj.url = "https://checkout.stripe.com/pay"
            mock_session.return_value = mock_session_obj
            
            result = stripe_service.create_checkout_session(
                customer_id="cus_test",
                price_id="price_test",
                success_url="http://localhost:5000/success",
                cancel_url="http://localhost:5000/cancel"
            )
            
            assert result["session_id"] == "sess_test123"
            assert "url" in result
    
    def test_upgrade_subscription(self, stripe_service):
        """Test subscription upgrade."""
        # Mock org
        mock_org = MagicMock()
        mock_org.id = "org123"
        mock_org.stripe_customer_id = "cus_test"
        mock_org.subscription_tier = SubscriptionTier.FREE
        
        # Mock Stripe subscription
        with patch('stripe.Subscription.create') as mock_sub_create:
            mock_sub = MagicMock()
            mock_sub.id = "sub_test123"
            mock_sub.status = "active"
            mock_sub.current_period_end = 9999999999
            
            # Mock price item
            mock_item = MagicMock()
            mock_item.price = MagicMock()
            mock_sub.items = MagicMock(data=[mock_item])
            
            mock_sub_create.return_value = mock_sub
            
            result = stripe_service.upgrade_subscription(
                mock_org,
                SubscriptionTier.PRO,
                "price_pro_monthly"
            )
            
            assert result["tier"] == "pro"
            assert result["subscription_id"] == "sub_test123"
            assert mock_org.subscription_tier == SubscriptionTier.PRO
    
    def test_cancel_subscription_at_period_end(self, stripe_service):
        """Test subscription cancellation (at period end)."""
        mock_org = MagicMock()
        mock_org.stripe_subscription_id = "sub_test"
        
        with patch('stripe.Subscription.modify') as mock_modify:
            mock_sub = MagicMock()
            mock_sub.status = "active"
            mock_sub.cancel_at_period_end = True
            
            mock_modify.return_value = mock_sub
            
            result = stripe_service.cancel_subscription(mock_org)
            
            assert result["cancel_at_period_end"] is True
            assert mock_org.stripe_subscription_id is None  # Cleared after cancel
    
    def test_handle_payment_succeeded_webhook(self, stripe_service):
        """Test payment succeeded webhook."""
        mock_org = MagicMock()
        
        with patch('backend.models.Organization.query') as mock_query:
            mock_query.filter_by.return_value.first.return_value = mock_org
            
            event_data = {
                "customer": "cus_test",
                "id": "in_123",
                "amount_paid": 9900
            }
            
            result = stripe_service._handle_payment_succeeded(event_data)
            
            # Should log and not raise
            assert result is None
    
    def test_get_invoice_history(self, stripe_service):
        """Test invoice retrieval."""
        with patch('stripe.Invoice.list') as mock_list:
            mock_invoice = MagicMock()
            mock_invoice.id = "in_test"
            mock_invoice.amount_paid = 9900
            mock_invoice.status = "paid"
            mock_invoice.created = 1234567890
            mock_invoice.invoice_pdf = "https://pdf.url"
            
            mock_list.return_value.data = [mock_invoice]
            
            result = stripe_service.get_invoice("sub_test")
            
            assert len(result["invoices"]) == 1
            assert result["invoices"][0]["id"] == "in_test"
