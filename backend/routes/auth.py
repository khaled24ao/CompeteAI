"""Authentication routes."""
import logging
from flask import Blueprint, request, jsonify
from pydantic import ValidationError

from backend.auth import AuthService, UserRole
from backend.utils.responses import api_success, api_error
from backend.database import get_session
from backend.models import User

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user.

    Request body:
        email: str (required)
        password: str (required)
        first_name: str (optional)
        last_name: str (optional)
        organization_name: str (optional)

    Returns:
        User info with JWT tokens
    """
    try:
        data = request.get_json()
        if not data:
            return api_error("Request body must be valid JSON", 400)

        email = data.get("email", "").strip()
        password = data.get("password", "").strip()
        first_name = data.get("first_name", "").strip() or None
        last_name = data.get("last_name", "").strip() or None
        org_name = data.get("organization_name", "").strip() or None

        # Basic validation
        if not email or "@" not in email:
            return api_error("Valid email is required", 400)
        if not password or len(password) < 8:
            return api_error("Password must be at least 8 characters", 400)

        result = AuthService.register(
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            organization_name=org_name,
        )

        return api_success(result, 201)

    except ValueError as e:
        logger.warning(f"Registration failed: {e}")
        return api_error(str(e), 400)
    except Exception as e:
        logger.error(f"Registration error: {e}", exc_info=True)
        return api_error("Registration failed", 500)


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate user.

    Request body:
        email: str
        password: str

    Returns:
        User info with JWT tokens
    """
    try:
        data = request.get_json()
        if not data:
            return api_error("Request body must be valid JSON", 400)

        email = data.get("email", "").strip()
        password = data.get("password", "")

        result = AuthService.login(email, password)
        return api_success(result, 200)

    except ValueError as e:
        logger.warning(f"Login failed: {e}")
        return api_error(str(e), 401)
    except Exception as e:
        logger.error(f"Login error: {e}", exc_info=True)
        return api_error("Login failed", 500)


@auth_bp.route("/refresh", methods=["POST"])
def refresh():
    """Refresh access token using refresh token.

    Request body:
        refresh_token: str

    Returns:
        New access token
    """
    try:
        data = request.get_json()
        if not data:
            return api_error("Request body must be valid JSON", 400)

        refresh_token = data.get("refresh_token", "").strip()
        if not refresh_token:
            return api_error("Refresh token required", 400)

        result = AuthService.refresh_tokens(refresh_token)
        return api_success(result, 200)

    except ValueError as e:
        return api_error(str(e), 401)
    except Exception as e:
        logger.error(f"Token refresh error: {e}", exc_info=True)
        return api_error("Token refresh failed", 500)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Logout user (revoke token)."""
    from flask_jwt_extended import get_jwt

    try:
        jwt_data = get_jwt()
        token_jti = jwt_data["jti"]
        AuthService.logout(token_jti)
        return api_success({"message": "Logged out successfully"}, 200)
    except Exception as e:
        logger.error(f"Logout error: {e}")
        return api_error("Logout failed", 500)


@auth_bp.route("/me", methods=["GET"])
def get_current_user():
    """Get current authenticated user info."""
    from backend.auth import get_current_user

    user = get_current_user()
    if not user:
        return api_error("Not authenticated", 401)

    from backend.database import get_session
    from backend.models import OrganizationMember

    session = get_session()
    try:
        member = session.query(OrganizationMember).filter(
            OrganizationMember.user_id == user.id,
            OrganizationMember.is_owner == True
        ).first()

        org_info = None
        if member:
            from backend.models import Organization
            org = session.query(Organization).filter(Organization.id == member.organization_id).first()
            if org:
                org_info = {
                    "id": str(org.id),
                    "name": org.name,
                    "tier": org.subscription_tier.value,
                }

        return api_success({
            "user": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role.value,
                "is_active": user.is_active,
                "email_verified": user.email_verified,
            },
            "organization": org_info,
        })
    finally:
        session.close()
