"""
Authentication endpoints.
"""

import os
from fastapi import APIRouter, HTTPException, Response, Request
from fastapi.responses import RedirectResponse, JSONResponse
from jose import jwt, JWTError
from datetime import datetime, timedelta

from backend.models import LoginResponse, UserInfo

router = APIRouter()

# Configuration
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

# OAuth configuration
OAUTH_CLIENT_ID = os.environ.get('OAUTH_CLIENT_ID')
OAUTH_CLIENT_SECRET = os.environ.get('OAUTH_CLIENT_SECRET')
OAUTH_REDIRECT_URI = os.environ.get('OAUTH_REDIRECT_URI', 'http://localhost:8000/api/auth/callback')


def create_access_token(data: dict, expires_delta: timedelta = None):
    """Create JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


@router.get("/login")
async def login():
    """Get login page or OAuth URL."""
    if not OAUTH_CLIENT_ID:
        # No OAuth configured - allow development mode
        return {"oauth_configured": False, "message": "OAuth not configured, using development mode"}

    # Return OAuth URL for frontend to redirect to
    oauth_url = (
        f"https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={OAUTH_CLIENT_ID}"
        f"&redirect_uri={OAUTH_REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=openid%20email%20profile"
        f"&access_type=offline"
    )

    return {"oauth_configured": True, "oauth_url": oauth_url}


@router.get("/callback")
async def oauth_callback(code: str = None, error: str = None):
    """Handle OAuth callback."""
    if error:
        raise HTTPException(status_code=400, detail=f"OAuth error: {error}")

    if not code:
        raise HTTPException(status_code=400, detail="No authorization code provided")

    # Exchange code for tokens
    import httpx

    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": OAUTH_CLIENT_ID,
                "client_secret": OAUTH_CLIENT_SECRET,
                "redirect_uri": OAUTH_REDIRECT_URI,
                "grant_type": "authorization_code",
            }
        )

        if token_response.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to exchange OAuth code")

        tokens = token_response.json()
        id_token = tokens.get("id_token")

        # Decode ID token to get user info
        user_info = jwt.decode(
            id_token,
            options={"verify_signature": False}  # Google's signature is already verified
        )

        user_email = user_info.get("email")
        user_name = user_info.get("name")

        # Create our own JWT token
        access_token = create_access_token(
            data={"sub": user_email, "name": user_name}
        )

        # Redirect to frontend with token
        frontend_url = os.environ.get('FRONTEND_URL', 'http://localhost:5173')
        return RedirectResponse(
            url=f"{frontend_url}/auth/callback?token={access_token}"
        )


@router.post("/logout")
async def logout():
    """Logout endpoint."""
    return {"success": True, "message": "Logged out"}


@router.get("/me")
async def get_current_user(request: Request):
    """Get current user from token."""
    # Get token from Authorization header
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        # Development mode - return default user
        if not OAUTH_CLIENT_ID:
            return UserInfo(email="analyst@dev.local", name="Development Analyst")
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = auth_header.split(" ")[1]

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        name = payload.get("name")

        if email is None:
            raise HTTPException(status_code=401, detail="Invalid token")

        return UserInfo(email=email, name=name)

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


@router.post("/dev-login")
async def dev_login():
    """Development login endpoint (no OAuth)."""
    if OAUTH_CLIENT_ID:
        raise HTTPException(status_code=403, detail="Development login disabled when OAuth is configured")

    # Create token for development user
    access_token = create_access_token(
        data={"sub": "analyst@dev.local", "name": "Development Analyst"}
    )

    return LoginResponse(
        access_token=access_token,
        user=UserInfo(email="analyst@dev.local", name="Development Analyst")
    )
