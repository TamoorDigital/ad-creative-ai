from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import func
from typing import List

from app.db.session import get_db
from app.models.models import User, Referral, ReferralEarning
from app.schemas.schemas import ReferralSummary, ReferralResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/referrals", tags=["referrals"])

@router.get("/summary", response_model=ReferralSummary)
async def get_referral_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 1. Fetch all referrals made by this user, joined with the user table to get referee emails
    referrals_stmt = (
        select(Referral, User.email)
        .join(User, Referral.referee_id == User.id)
        .filter(Referral.referrer_id == current_user.id)
        .order_by(Referral.created_at.desc())
    )
    referrals_res = await db.execute(referrals_stmt)
    results = referrals_res.all()
    
    referral_list = []
    total_referred = 0
    active_referrals = 0
    
    for ref, email in results:
        total_referred += 1
        if ref.status == "active":
            active_referrals += 1
            
        referral_list.append(
            ReferralResponse(
                id=ref.id,
                referee_email=email,
                status=ref.status,
                created_at=ref.created_at
            )
        )
        
    # 2. Calculate sum of referral earnings
    earnings_stmt = select(func.sum(ReferralEarning.amount)).filter(ReferralEarning.referrer_id == current_user.id)
    earnings_res = await db.execute(earnings_stmt)
    total_earnings = earnings_res.scalar() or 0.0

    return ReferralSummary(
        referral_code=current_user.referral_code,
        total_referred=total_referred,
        active_referrals=active_referrals,
        total_earnings=total_earnings,
        referrals=referral_list
    )
