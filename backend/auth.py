"""Authentication and Authorization service."""
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from functools import wraps
from flask import current_app, request
from flask_jwt_extended import (
    JWTManager, create_access_token, create_refresh_token,
    get_jwt_identity, get_jwt, verify_jwt_in_request,
    current_user as jwt_current_user
)
from werkzeug.security import generate_password_hash, check_password_hash

logger = logging.getLogger(__name__)

# Import models for type hints (avoid circular imports with deferred imports inside functions)
from backend.models import UserRole, SubscriptionTier

# JWT manager instance
jwt = JWTManager()


# ---- User Loader Callbacks ----

def init_jwt(app):
    """Initialize JWT manager with Flask app."""
    jwt.init_app(app)

    @jwt.user_lookup_loader
    def user_lookup_callback(_jwt_header, jwt_data):
        """Load user from JWT identity."""
        from backend.database import get_session
        from backend.models import User

        identity = jwt_data.get("sub")
        if identity is None:
            return None

        session = get_session()
        try:
            user = session.query(User).filter(User.id == uuid.UUID(identity)).first()
            return user
        finally:
            session.close()


@jwt.token_in_blocklist_loader
def check_if_token_revoked(_jwt_header, jwt_payload):
    """Check if token is in blocklist (for logout)."""
    from backend.database import get_session
    from backend.models import TokenBlocklist

    jti = jwt_payload["jti"]
    session = get_session()
    try:
        token = session.query(TokenBlocklist).filter(TokenBlocklist.jti == jti).first()
        return token is not None
    finally:
        session.close()


# ---- Auth Service ----

class AuthService:
    """Service for authentication and user management."""

    @staticmethod
    def register(
        email: str,
        password: str,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        organization_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Register a new user.

        Args:
            email: User email
            password: Plain password (will be hashed)
            first_name: Optional first name
            last_name: Optional last name
            organization_name: Optional organization to create

        Returns:
            Dict with user info and tokens

        Raises:
            ValueError: If email already exists
        """
        from backend.database import get_session
        from backend.models import User, Organization, OrganizationMember

        session = get_session()

        try:
            # Check if user exists
            existing = session.query(User).filter(User.email == email).first()
            if existing:
                raise ValueError("Email already registered")

            # Create user
            user = User(
                email=email,
                password_hash=generate_password_hash(password),
                first_name=first_name,
                last_name=last_name,
                role=UserRole.ADMIN if organization_name else UserRole.ANALYST,
            )
            session.add(user)
            session.flush()  # Get ID

            # Create organization if provided
            if organization_name:
                from backend.models import SubscriptionTier
                org = Organization(
                    name=organization_name,
                    slug=organization_name.lower().replace(" ", "-"),
                    subscription_tier=SubscriptionTier.FREE,
                )
                session.add(org)
                session.flush()

                # Add user as owner
                member = OrganizationMember(
                    user_id=user.id,
                    organization_id=org.id,
                    role=UserRole.ADMIN,
                    is_owner=True,
                )
                session.add(member)

            session.commit()

            # Generate tokens
            access_token = create_access_token(
                identity=str(user.id),
                additional_claims={"role": user.role.value},
                expires_delta=timedelta(days=30),
            )
            refresh_token = create_refresh_token(
                identity=str(user.id),
                expires_delta=timedelta(days=60),
            )

            logger.info(f"User registered: {email}")

            return {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role.value,
                },
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "Bearer",
                "expires_in": 30 * 24 * 3600,  # 30 days
            }

        finally:
            session.close()

    @staticmethod
    def login(email: str, password: str) -> Dict[str, Any]:
        """Authenticate user and return tokens.

        Args:
            email: User email
            password: Plain password

        Returns:
            Dict with user info and tokens

        Raises:
            ValueError: If credentials invalid
        """
        from backend.database import get_session
        from backend.models import User

        session = get_session()

        try:
            user = session.query(User).filter(User.email == email).first()
            if not user or not check_password_hash(user.password_hash, password):
                raise ValueError("Invalid email or password")

            if not user.is_active:
                raise ValueError("Account deactivated")

            access_token = create_access_token(
                identity=str(user.id),
                additional_claims={"role": user.role.value},
                expires_delta=timedelta(days=30),
            )
            refresh_token = create_refresh_token(
                identity=str(user.id),
                expires_delta=timedelta(days=60),
            )

            logger.info(f"User logged in: {email}")

            return {
                "user": {
                    "id": str(user.id),
                    "email": user.email,
                    "full_name": user.full_name,
                    "role": user.role.value,
                },
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "Bearer",
                "expires_in": 30 * 24 * 3600,
            }

        finally:
            session.close()

    @staticmethod
    def refresh_tokens(refresh_token: str) -> Dict[str, Any]:
        """Get new access token using refresh token.

        Args:
            refresh_token: Valid refresh token

        Returns:
            Dict with new access token

        Raises:
            ValueError: If refresh token invalid
        """
        from backend.database import get_session
        from backend.models import User

        # Decode refresh token
        try:
            from flask_jwt_extended import decode_token
            decoded = decode_token(refresh_token)
            user_id = decoded["sub"]
        except Exception as e:
            raise ValueError(f"Invalid refresh token: {e}")

        session = get_session()
        try:
            user = session.query(User).filter(User.id == uuid.UUID(user_id)).first()
            if not user:
                raise ValueError("User not found")

            access_token = create_access_token(
                identity=str(user.id),
                additional_claims={"role": user.role.value},
                expires_delta=timedelta(days=30),
            )

            return {
                "access_token": access_token,
                "token_type": "Bearer",
                "expires_in": 30 * 24 * 3600,
            }

        finally:
            session.close()

    @staticmethod
    def logout(token_jti: str):
        """Add token to blocklist (logout).

        Args:
            token_jti: JWT JTI claim
        """
        from backend.database import get_session
        from backend.models import TokenBlocklist

        session = get_session()
        try:
            blocklist_entry = TokenBlocklist(jti=token_jti)
            session.add(blocklist_entry)
            session.commit()
            logger.info(f"Token revoked: {token_jti}")
        except Exception as e:
            logger.error(f"Logout error: {e}")
            session.rollback()
        finally:
            session.close()


# ---- Helper Functions ----

def get_current_user() -> Optional[Any]:
    """Get current authenticated user from JWT."""
    try:
        verify_jwt_in_request()
        return jwt_current_user
    except Exception:
        return None


def require_role(roles: List[UserRole]):
    """Decorator to require specific roles.

    Example:
        @require_role([UserRole.ADMIN, UserRole.ANALYST])
        def analyze():
            ...
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = get_current_user()
            if not user:
                from flask import jsonify
                return jsonify({"error": "Authentication required"}), 401

            if user.role not in roles:
                from flask import jsonify
                return jsonify({"error": "Insufficient permissions"}), 403

            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_subscription(min_tier: SubscriptionTier):
    """Decorator to require minimum subscription tier."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            from backend.database import get_session
            from backend.models import Organization, OrganizationMember

            user = get_current_user()
            if not user:
                from flask import jsonify
                return jsonify({"error": "Authentication required"}), 401

            session = get_session()
            try:
                # Get user's organization
                member = session.query(OrganizationMember).filter(
                    OrganizationMember.user_id == user.id,
                    OrganizationMember.is_owner == True  # noqa: E712
                ).first()

                if not member:
                    return jsonify({"error": "No organization found"}), 403

                org = session.query(Organization).filter(
                    Organization.id == member.organization_id
                ).first()

                # Tier hierarchy
                tier_order = {
                    SubscriptionTier.FREE: 0,
                    SubscriptionTier.STARTER: 1,
                    SubscriptionTier.PRO: 2,
                    SubscriptionTier.ENTERPRISE: 3,
                }

                if tier_order.get(org.subscription_tier, 0) < tier_order.get(min_tier, 0):
                    return jsonify({
                        "error": f"Requires {min_tier.value} subscription or higher",
                        "required": min_tier.value,
                        "current": org.subscription_tier.value,
                    }), 403

                return f(*args, **kwargs)
            finally:
                session.close()
        return decorated_function
    return decorator
