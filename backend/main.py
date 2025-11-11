"""
FastAPI backend for Castalia vulnerability triage system.
"""

import os
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api import auth, findings, triage, tickets, stats, logs, rules

# Configuration
DB_PATH = os.environ.get('DB_PATH', 'output/triage.db')
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# Create FastAPI app
app = FastAPI(
    title="Castalia Triage API",
    description="Vulnerability triage and management system",
    version="2.0.0",
)

# CORS middleware for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],  # Vite default ports
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(findings.router, prefix="/api/findings", tags=["findings"])
app.include_router(triage.router, prefix="/api/triage", tags=["triage"])
app.include_router(tickets.router, prefix="/api/tickets", tags=["tickets"])
app.include_router(stats.router, prefix="/api/stats", tags=["stats"])
app.include_router(logs.router, prefix="/api/logs", tags=["logs"])
app.include_router(rules.router, prefix="/api/rules", tags=["rules"])


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "service": "castalia-api"}


@app.get("/api/health")
async def health():
    """Detailed health check."""
    return {
        "status": "healthy",
        "database": DB_PATH,
        "version": "2.0.0"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,  # Enable hot reload in development
    )
