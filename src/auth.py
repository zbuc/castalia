"""
OAuth authentication module for production access control.

Supports Okta and Auth0 OAuth providers with email domain restriction.
Only active when ENABLE_AUTH=true in environment.
"""

import os
from functools import wraps
from flask import session, redirect, request, url_for
from authlib.integrations.flask_client import OAuth


class OAuthManager:
    """Manage OAuth authentication with Okta or Auth0."""

    def __init__(self, app=None, provider='okta'):
        """
        Initialize OAuth manager.

        Args:
            app: Flask application instance
            provider: 'okta' or 'auth0'
        """
        self.provider = provider.lower()
        self.oauth = OAuth()
        self.client = None

        if app:
            self.init_app(app)

    def init_app(self, app):
        """Initialize with Flask app."""
        self.oauth.init_app(app)

        if self.provider == 'okta':
            self._setup_okta()
        elif self.provider == 'auth0':
            self._setup_auth0()
        else:
            raise ValueError(f"Unsupported OAuth provider: {self.provider}")

    def _setup_okta(self):
        """Configure Okta OAuth client."""
        okta_domain = os.environ.get('OKTA_DOMAIN')
        if not okta_domain:
            raise ValueError("OKTA_DOMAIN not configured")

        # Ensure domain has https://
        if not okta_domain.startswith('https://'):
            okta_domain = f'https://{okta_domain}'

        self.client = self.oauth.register(
            name='okta',
            client_id=os.environ.get('OKTA_CLIENT_ID'),
            client_secret=os.environ.get('OKTA_CLIENT_SECRET'),
            server_metadata_url=f'{okta_domain}/.well-known/openid-configuration',
            client_kwargs={
                'scope': 'openid profile email',
            }
        )

    def _setup_auth0(self):
        """Configure Auth0 OAuth client."""
        auth0_domain = os.environ.get('AUTH0_DOMAIN')
        if not auth0_domain:
            raise ValueError("AUTH0_DOMAIN not configured")

        # Ensure domain has https://
        if not auth0_domain.startswith('https://'):
            auth0_domain = f'https://{auth0_domain}'

        self.client = self.oauth.register(
            name='auth0',
            client_id=os.environ.get('AUTH0_CLIENT_ID'),
            client_secret=os.environ.get('AUTH0_CLIENT_SECRET'),
            api_base_url=auth0_domain,
            access_token_url=f'{auth0_domain}/oauth/token',
            authorize_url=f'{auth0_domain}/authorize',
            client_kwargs={
                'scope': 'openid profile email',
            }
        )

    def get_login_url(self, redirect_uri):
        """
        Generate OAuth authorization URL.

        Args:
            redirect_uri: Where to redirect after OAuth callback

        Returns:
            Authorization URL string
        """
        if not self.client:
            raise RuntimeError("OAuth client not initialized")

        return self.client.authorize_redirect(redirect_uri).location

    def handle_callback(self):
        """
        Handle OAuth callback and exchange code for token.

        Returns:
            dict: User info with 'email' and 'name' keys

        Raises:
            Exception: If token exchange or user info fetch fails
        """
        if not self.client:
            raise RuntimeError("OAuth client not initialized")

        # Exchange authorization code for access token
        token = self.client.authorize_access_token()

        # Get user info
        if self.provider == 'okta':
            user_info = self.client.userinfo(token=token)
        elif self.provider == 'auth0':
            user_info = self.client.userinfo()

        return {
            'email': user_info.get('email', ''),
            'name': user_info.get('name', user_info.get('email', 'Unknown')),
            'sub': user_info.get('sub', '')  # Unique user ID
        }

    @staticmethod
    def validate_email_domain(email):
        """
        Check if email domain is in allowed list.

        Args:
            email: Email address to validate

        Returns:
            bool: True if email domain is allowed
        """
        allowed_domains = os.environ.get('ALLOWED_EMAIL_DOMAINS', '')

        # If no restriction, allow all
        if not allowed_domains:
            return True

        # Parse allowed domains (comma-separated)
        allowed = [d.strip().lower() for d in allowed_domains.split(',')]

        # Extract domain from email
        if '@' not in email:
            return False

        domain = email.split('@')[1].lower()

        return domain in allowed


def get_current_user():
    """
    Get current user email from session.

    Returns:
        str: User email if authenticated, or 'analyst' if not
    """
    return session.get('user_email', 'analyst')


def is_authenticated():
    """
    Check if user is authenticated.

    Returns:
        bool: True if user_email exists in session
    """
    return 'user_email' in session


def auth_required(f):
    """
    Decorator to protect routes with authentication.

    Only enforces auth if ENABLE_AUTH environment variable is true.
    Redirects to /login if not authenticated.

    Usage:
        @app.route('/protected')
        @auth_required
        def protected_route():
            return 'Secret data'
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if auth is enabled
        auth_enabled = os.environ.get('ENABLE_AUTH', 'false').lower() == 'true'

        if not auth_enabled:
            # Auth disabled, allow access
            return f(*args, **kwargs)

        # Auth enabled, check if user is authenticated
        if not is_authenticated():
            return redirect('/login')

        return f(*args, **kwargs)

    return decorated_function
