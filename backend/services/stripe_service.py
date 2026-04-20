"""Stripe subscription and billing service."""
import logging
import stripe
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from decimal import Decimal

from backend.config import Config
from backend.models import (
    Organization, SubscriptionTier, 
    UsageLog, db
)

logger = logging.getLogger(__name__)

# Initialize Stripe
if Config.STRIPE_SECRET_KEY:
    stripe.api_key = Config.STRIPE_SECRET_KEY


@dataclass
class SubscriptionPlan:
    """Subscription plan definition."""
    tier: SubscriptionTier
    name: str
    price_monthly: int  # in cents
    price_yearly: int
    features: List[str]
    limits: Dict[str, int]


# Define subscription plans
PLANS = {
    SubscriptionTier.FREE: SubscriptionPlan(
        tier=SubscriptionTier.FREE,
        name="Free",
        price_monthly=0,
        price_yearly=0,
        features=[
            "3 analyses per month",
            "Basic competitor search",
            "JSON export",
            "Email support"
        ],
        limits={
            "analyses_per_month": 3,
            "competitors_per_analysis": 5,
            "api_calls_per_month": 1000,
            "team_members": 1,
        }
    ),
    SubscriptionTier.STARTER: SubscriptionPlan(
        tier=SubscriptionTier.STARTER,
        name="Starter",
        price_monthly=2900,  # $29/month
        price_yearly=29000,  # $290/year (2 months free)
        features=[
            "50 analyses per month",
            "Advanced search (News, Reddit)",
            "All export formats (PDF, CSV, MD)",
            "Priority support",
            "Basic alerts"
        ],
        limits={
            "analyses_per_month": 50,
            "competitors_per_analysis": 15,
            "api_calls_per_month": 10000,
            "team_members": 3,
        }
    ),
    SubscriptionTier.PRO: SubscriptionPlan(
        tier=SubscriptionTier.PRO,
        name="Pro",
        price_monthly=9900,  # $99/month
        price_yearly=99000,  # $990/year
        features=[
            "Unlimited analyses",
            "All search sources (Trustpilot too)",
            "Scheduled reports",
            "Advanced analytics dashboard",
            "API access",
            "Dedicated support"
        ],
        limits={
            "analyses_per_month": 500,  # effectively unlimited for billing
            "competitors_per_analysis": 50,
            "api_calls_per_month": 100000,
            "team_members": 10,
        }
    ),
    SubscriptionTier.ENTERPRISE: SubscriptionPlan(
        tier=SubscriptionTier.ENTERPRISE,
        name="Enterprise",
        price_monthly=49900,  # $499/month
        price_yearly=499000,  # $4,990/year
        features=[
            "Everything in Pro",
            "Unlimited everything",
            "Custom integrations",
            "SSO/SAML",
            "Dedicated account manager",
            "SLA guarantees",
            "Custom AI models"
        ],
        limits={
            "analyses_per_month": -1,  # unlimited
            "competitors_per_analysis": 100,
            "api_calls_per_month": -1,
            "team_members": -1,
        }
    ),
}


class BillingError(Exception):
    """Custom exception for billing operations."""
    pass


class SubscriptionService:
    """Stripe subscription management service."""
    
    def __init__(self):
        self.stripe = stripe
        self.plans = PLANS
    
    def create_customer(self, organization: Organization, email: str) -> str:
        """Create Stripe customer for organization.
        
        Args:
            organization: Organization model
            email: Customer email
            
        Returns:
            Stripe customer ID
        """
        try:
            customer = self.stripe.Customer.create(
                email=email,
                name=organization.name,
                metadata={
                    "org_id": str(organization.id),
                    "org_slug": organization.slug
                }
            )
            organization.stripe_customer_id = customer.id
            db.session.commit()
            logger.info(f"Created Stripe customer {customer.id} for org {organization.id}")
            return customer.id
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating customer: {e}")
            raise BillingError(f"Failed to create customer: {e}")
    
    def create_checkout_session(
        self, 
        customer_id: str,
        price_id: str,
        success_url: str,
        cancel_url: str,
        billing_cycle: str = "monthly"
    ) -> Dict[str, Any]:
        """Create Stripe Checkout session for subscription.
        
        Args:
            customer_id: Stripe customer ID
            price_id: Stripe price ID
            success_url: Redirect URL after success
            cancel_url: Redirect URL after cancel
            billing_cycle: 'monthly' or 'yearly'
            
        Returns:
            Checkout session dict
        """
        try:
            session = self.stripe.checkout.Session.create(
                customer=customer_id,
                payment_method_types=['card'],
                line_items=[{
                    'price': price_id,
                    'quantity': 1,
                }],
                mode='subscription',
                success_url=success_url + '?session_id={CHECKOUT_SESSION_ID}',
                cancel_url=cancel_url,
                allow_promotion_codes=True,
                billing_cycle_anchor='now' if billing_cycle == 'monthly' else None,
            )
            logger.info(f"Created checkout session {session.id} for customer {customer_id}")
            return {
                "session_id": session.id,
                "url": session.url,
                "customer_id": customer_id
            }
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating checkout: {e}")
            raise BillingError(f"Failed to create checkout session: {e}")
    
    def create_price(self, tier: SubscriptionTier, billing_cycle: str = "monthly") -> str:
        """Create Stripe price for a subscription tier.
        
        Note: This should be run once during setup, not at runtime.
        Prices are created in Stripe Dashboard and price IDs stored in config.
        """
        plan = self.plans[tier]
        amount = plan.price_monthly if billing_cycle == "monthly" else plan.price_yearly
        
        try:
            price = self.stripe.Price.create(
                unit_amount=amount,
                currency="usd",
                recurring={
                    "interval": "month" if billing_cycle == "monthly" else "year"
                },
                product_data={
                    "name": plan.name,
                    "description": f"CompeteAI {plan.name} plan - {billing_cycle}"
                }
            )
            logger.info(f"Created price {price.id} for {tier.value} ({billing_cycle})")
            return price.id
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error creating price: {e}")
            raise BillingError(f"Failed to create price: {e}")
    
    def upgrade_subscription(
        self, 
        organization: Organization,
        new_tier: SubscriptionTier,
        price_id: str
    ) -> Dict[str, Any]:
        """Upgrade organization's subscription.
        
        Args:
            organization: Organization model
            new_tier: New subscription tier
            price_id: Stripe price ID
            
        Returns:
            Subscription update result
        """
        if not organization.stripe_customer_id:
            raise BillingError("Organization has no Stripe customer")
        
        try:
            # Create or update subscription
            subscription = self.stripe.Subscription.create(
                customer=organization.stripe_customer_id,
                items=[{"price": price_id}],
                expand=["latest_invoice.payment_intent"],
                metadata={
                    "org_id": str(organization.id),
                    "tier": new_tier.value
                }
            )
            
            # Update organization record
            organization.subscription_tier = new_tier
            organization.stripe_subscription_id = subscription.id
            
            # Update limits based on tier
            plan = self.plans[new_tier]
            organization.max_analyses_per_month = plan.limits["analyses_per_month"]
            organization.max_competitors_per_analysis = plan.limits["competitors_per_analysis"]
            organization.max_api_calls_per_month = plan.limits["api_calls_per_month"]
            
            db.session.commit()
            
            logger.info(f"Upgraded org {organization.id} to {new_tier.value}")
            
            return {
                "subscription_id": subscription.id,
                "status": subscription.status,
                "tier": new_tier.value,
                "current_period_end": subscription.current_period_end,
            }
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error upgrading subscription: {e}")
            raise BillingError(f"Failed to upgrade subscription: {e}")
    
    def cancel_subscription(self, organization: Organization) -> Dict[str, Any]:
        """Cancel organization's subscription.
        
        Args:
            organization: Organization model
            
        Returns:
            Cancellation result
        """
        if not organization.stripe_subscription_id:
            # No active subscription, downgrade to free
            organization.subscription_tier = SubscriptionTier.FREE
            db.session.commit()
            return {"status": "canceled", "tier": "free"}
        
        try:
            # Cancel at period end (don't immediately cancel)
            subscription = self.stripe.Subscription.modify(
                organization.stripe_subscription_id,
                cancel_at_period_end=True
            )
            
            logger.info(f"Subscription {subscription.id} scheduled for cancellation")
            
            return {
                "subscription_id": subscription.id,
                "status": subscription.status,
                "cancel_at_period_end": subscription.cancel_at_period_end,
                "current_period_end": subscription.current_period_end,
            }
            
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error canceling subscription: {e}")
            raise BillingError(f"Failed to cancel subscription: {e}")
    
    def handle_webhook(self, payload: Dict[str, Any], signature: str) -> Dict[str, Any]:
        """Handle Stripe webhook events.
        
        Args:
            payload: Webhook event payload
            signature: Stripe signature header
            
        Returns:
            Processing result
        """
        if not Config.STRIPE_WEBHOOK_SECRET:
            raise BillingError("Stripe webhook secret not configured")
        
        try:
            event = self.stripe.Webhook.construct_event(
                payload, signature, Config.STRIPE_WEBHOOK_SECRET
            )
        except ValueError as e:
            logger.error(f"Invalid webhook payload: {e}")
            raise BillingError(f"Invalid payload: {e}")
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Invalid webhook signature: {e}")
            raise BillingError(f"Invalid signature: {e}")
        
        # Process event
        event_type = event["type"]
        event_data = event["data"]["object"]
        
        logger.info(f"Processing Stripe webhook: {event_type}")
        
        if event_type == "customer.subscription.updated":
            self._handle_subscription_updated(event_data)
        elif event_type == "customer.subscription.deleted":
            self._handle_subscription_canceled(event_data)
        elif event_type == "invoice.payment_succeeded":
            self._handle_payment_succeeded(event_data)
        elif event_type == "invoice.payment_failed":
            self._handle_payment_failed(event_data)
        
        return {"status": "processed", "type": event_type}
    
    def _handle_subscription_updated(self, subscription: Dict[str, Any]):
        """Handle subscription update webhook."""
        customer_id = subscription["customer"]
        org = Organization.query.filter_by(stripe_customer_id=customer_id).first()
        
        if not org:
            logger.warning(f"Organization not found for customer {customer_id}")
            return
        
        # Map Stripe price ID to tier
        # This requires mapping price IDs to tiers in your config
        # For now, we'll infer from product name
        product_id = subscription["items"]["data"][0]["price"]["product"]
        product = self.stripe.Product.retrieve(product_id)
        
        tier_name = product.name.lower()
        if "enterprise" in tier_name:
            tier = SubscriptionTier.ENTERPRISE
        elif "pro" in tier_name:
            tier = SubscriptionTier.PRO
        elif "starter" in tier_name:
            tier = SubscriptionTier.STARTER
        else:
            tier = SubscriptionTier.FREE
        
        org.subscription_tier = tier
        plan = self.plans[tier]
        org.max_analyses_per_month = plan.limits["analyses_per_month"]
        org.max_competitors_per_analysis = plan.limits["competitors_per_analysis"]
        org.max_api_calls_per_month = plan.limits["api_calls_per_month"]
        
        db.session.commit()
        logger.info(f"Updated org {org.id} subscription to {tier.value}")
    
    def _handle_subscription_canceled(self, subscription: Dict[str, Any]):
        """Handle subscription cancellation webhook."""
        customer_id = subscription["customer"]
        org = Organization.query.filter_by(stripe_customer_id=customer_id).first()
        
        if org:
            org.subscription_tier = SubscriptionTier.FREE
            org.stripe_subscription_id = None
            db.session.commit()
            logger.info(f"Canceled subscription for org {org.id}, downgraded to free")
    
    def _handle_payment_succeeded(self, invoice: Dict[str, Any]):
        """Handle successful payment."""
        customer_id = invoice["customer"]
        org = Organization.query.filter_by(stripe_customer_id=customer_id).first()
        
        if org:
            # Reset monthly quotas on successful payment
            # Implementation depends on your usage tracking logic
            logger.info(f"Payment succeeded for org {org.id}")
    
    def _handle_payment_failed(self, invoice: Dict[str, Any]):
        """Handle failed payment."""
        customer_id = invoice["customer"]
        org = Organization.query.filter_by(stripe_customer_id=customer_id).first()
        
        if org:
            logger.warning(f"Payment failed for org {org.id}, marking as delinquent")
            # Could send notification, downgrade after grace period, etc.
    
    def get_invoice(self, subscription_id: str) -> Dict[str, Any]:
        """Get invoice history for a subscription."""
        try:
            invoices = self.stripe.Invoice.list(
                subscription=subscription_id,
                limit=10
            )
            return {
                "invoices": [
                    {
                        "id": inv.id,
                        "amount": inv.amount_paid,
                        "status": inv.status,
                        "date": inv.created,
                        "pdf_url": inv.invoice_pdf
                    }
                    for inv in invoices.data
                ]
            }
        except stripe.error.StripeError as e:
            logger.error(f"Stripe error getting invoices: {e}")
            raise BillingError(f"Failed to get invoices: {e}")


# Singleton instance
_subscription_service: Optional[SubscriptionService] = None


def get_subscription_service() -> SubscriptionService:
    """Get singleton subscription service."""
    global _subscription_service
    if _subscription_service is None:
        _subscription_service = SubscriptionService()
    return _subscription_service
