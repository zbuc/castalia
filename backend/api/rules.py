"""
Rule recommendations endpoints.
"""

import os
import sys
from pathlib import Path
from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.rule_recommender import RuleRecommender

router = APIRouter()

# Get project root (backend/ -> castalia/)
PROJECT_ROOT = Path(__file__).parent.parent.parent
DB_PATH = os.environ.get('DB_PATH', str(PROJECT_ROOT / 'output' / 'triage.db'))


class RuleRecommendation(BaseModel):
    """Rule recommendation model."""
    type: str
    pattern: str
    condition: Dict[str, Any]
    decision: str
    confidence: float
    sample_size: int
    rationale: str
    rule_code: str


class ApproveRuleRequest(BaseModel):
    """Request to approve a rule."""
    recommendation: Dict[str, Any]


@router.get("/recommendations", response_model=List[RuleRecommendation])
async def get_rule_recommendations():
    """Get all rule recommendations based on triage history."""
    recommender = RuleRecommender(db_path=DB_PATH)
    recommendations = recommender.analyze_patterns()

    return [RuleRecommendation(**rec) for rec in recommendations]


@router.post("/approve")
async def approve_rule(request: ApproveRuleRequest):
    """Approve a recommended rule."""
    recommender = RuleRecommender(db_path=DB_PATH)
    recommender.save_recommendation(request.recommendation, approved=True)

    return {"status": "success", "message": "Rule approved successfully"}


@router.get("/approved", response_model=List[RuleRecommendation])
async def get_approved_rules():
    """Get all approved rules."""
    recommender = RuleRecommender(db_path=DB_PATH)
    approved = recommender.get_approved_rules()

    # Convert from dict to RuleRecommendation
    result = []
    for rule in approved:
        # Parse the JSON condition string back to dict
        import json
        if isinstance(rule['condition'], str):
            rule['condition'] = json.loads(rule['condition'])
        result.append(RuleRecommendation(**rule))

    return result
