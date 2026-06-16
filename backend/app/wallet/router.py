from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List

from app.db.session import get_db
from app.models.models import User, Wallet, Transaction
from app.schemas.schemas import WalletResponse, TransactionResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/wallet", tags=["wallet"])

@router.get("/balance", response_model=WalletResponse)
async def get_balance(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Wallet).filter(Wallet.user_id == current_user.id)
    result = await db.execute(stmt)
    wallet = result.scalars().first()
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
    return wallet

@router.get("/transactions", response_model=List[TransactionResponse])
async def get_transactions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Fetch wallet
    wallet_stmt = select(Wallet).filter(Wallet.user_id == current_user.id)
    wallet_res = await db.execute(wallet_stmt)
    wallet = wallet_res.scalars().first()
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )

    # Fetch transactions in descending order of creation
    tx_stmt = (
        select(Transaction)
        .filter(Transaction.wallet_id == wallet.id)
        .order_by(Transaction.created_at.desc())
    )
    tx_res = await db.execute(tx_stmt)
    transactions = tx_res.scalars().all()
    
    return list(transactions)
