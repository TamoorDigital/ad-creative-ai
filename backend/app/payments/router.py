from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from uuid import UUID

from app.db.session import get_db
from app.models.models import User, Wallet, Transaction, ReferralEarning
from app.schemas.schemas import DepositRequest, DepositResponse
from app.core.config import settings
from app.core.security import get_current_user

router = APIRouter(prefix="/payments", tags=["payments"])

@router.post("/deposit", response_model=DepositResponse)
async def create_deposit(
    payload: DepositRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 1. Fetch user's wallet
    wallet_stmt = select(Wallet).filter(Wallet.user_id == current_user.id)
    wallet_res = await db.execute(wallet_stmt)
    wallet = wallet_res.scalars().first()
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )
        
    # 2. Log a pending transaction in DB
    new_tx = Transaction(
        wallet_id=wallet.id,
        amount=payload.amount,
        type="deposit",
        status="pending"
    )
    db.add(new_tx)
    await db.flush()
    tx_id = new_tx.id
    await db.commit()

    # 3. Create Cashmaal parameters
    checkout_params = {
        "web_id": settings.CASHMAAL_WEB_ID,
        "amount": f"{payload.amount:.2f}",
        "currency": "USD",
        "client_email": current_user.email,
        "succes_url": settings.CASHMAAL_SUCCESS_URL,
        "cancel_url": settings.CASHMAAL_CANCEL_URL,
        "order_id": str(tx_id),
        "addi_info": f"AdCreative Deposit - {current_user.email}"
    }

    return DepositResponse(
        action_url="https://cmaal.com/Pay/",
        params=checkout_params
    )

@router.post("/cashmaal-ipn")
async def cashmaal_ipn(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    # 1. Extract form values sent via application/x-www-form-urlencoded
    form_data = await request.form()
    
    ipn_key = form_data.get("ipn_key")
    cm_tid = form_data.get("CM_TID")
    cm_status = form_data.get("status")  # '1' = Success, '2' = Pending, '0' = Cancelled
    amount_str = form_data.get("Amount")
    order_id_str = form_data.get("order_id")

    # 2. Check if IPN Key matches Cashmaal secret
    if not ipn_key or ipn_key != settings.CASHMAAL_SECRET:
        return Response(content="Error! Invalid IPN Key", status_code=status.HTTP_400_BAD_REQUEST)

    if not order_id_str:
        return Response(content="Error! Missing order_id", status_code=status.HTTP_400_BAD_REQUEST)

    try:
        order_uuid = UUID(order_id_str)
    except ValueError:
        return Response(content="Error! Invalid order_id format", status_code=status.HTTP_400_BAD_REQUEST)

    # 3. Fetch matching transaction
    tx_stmt = select(Transaction).filter(Transaction.id == order_uuid)
    tx_res = await db.execute(tx_stmt)
    transaction = tx_res.scalars().first()

    if not transaction:
        return Response(content="Error! Transaction not found", status_code=status.HTTP_400_BAD_REQUEST)

    # 4. Check for Idempotency
    # If the transaction has already been completed, return **OK** immediately
    if transaction.status == "completed":
        return Response(content="**OK**", media_type="text/plain")

    # 5. Process Payment Status
    if cm_status == "1":  # Completed payment
        payment_amount = float(amount_str) if amount_str else transaction.amount
        
        # Mark transaction as completed and record reference ID
        transaction.status = "completed"
        transaction.reference = cm_tid
        
        # Credit user wallet
        wallet_stmt = select(Wallet).filter(Wallet.id == transaction.wallet_id)
        wallet_res = await db.execute(wallet_stmt)
        user_wallet = wallet_res.scalars().first()
        
        if user_wallet:
            user_wallet.balance += payment_amount
            
            # Fetch user to check for referrer
            user_stmt = select(User).filter(User.id == user_wallet.user_id)
            user_res = await db.execute(user_stmt)
            user = user_res.scalars().first()
            
            # 6. Apply Referral commission (1% lifetime)
            if user and user.referred_by_id and user.referral_status == "active":
                # Verify referrer exists and is active
                referrer_stmt = select(User).filter(User.id == user.referred_by_id)
                referrer_res = await db.execute(referrer_stmt)
                referrer = referrer_res.scalars().first()
                
                if referrer and referrer.referral_status == "active":
                    commission = payment_amount * 0.01
                    
                    # Fetch referrer's wallet
                    ref_wallet_stmt = select(Wallet).filter(Wallet.user_id == referrer.id)
                    ref_wallet_res = await db.execute(ref_wallet_stmt)
                    ref_wallet = ref_wallet_res.scalars().first()
                    
                    if ref_wallet:
                        # Add commission to balance
                        ref_wallet.balance += commission
                        
                        # Log commission transaction
                        ref_tx = Transaction(
                            wallet_id=ref_wallet.id,
                            amount=commission,
                            type="referral_bonus",
                            status="completed",
                            reference=f"ref_{transaction.id}"
                        )
                        db.add(ref_tx)
                        await db.flush()
                        
                        # Log referral earning record
                        ref_earning = ReferralEarning(
                            referrer_id=referrer.id,
                            referee_id=user.id,
                            transaction_id=transaction.id,
                            amount=commission
                        )
                        db.add(ref_earning)

        await db.commit()
        # You MUST output '**OK**' so Cashmaal knows to stop resending the callback
        return Response(content="**OK**", media_type="text/plain")

    elif cm_status in ["0", "cancelled"]:  # Cancelled/failed
        transaction.status = "failed"
        transaction.reference = cm_tid
        await db.commit()
        return Response(content="**OK**", media_type="text/plain")

    # For pending or other states, we return OK to acknowledge but do not credit
    return Response(content="**OK**", media_type="text/plain")
