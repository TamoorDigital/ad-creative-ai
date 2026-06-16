import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.db.session import get_db
from app.models.models import User, Wallet, Referral
from app.schemas.schemas import UserCreate, UserLogin, Token, UserResponse
from app.core.security import get_password_hash, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])

def generate_referral_code() -> str:
    """Generate a unique 8-character referral code."""
    return str(uuid.uuid4())[:8].upper()

@router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    user_data: UserCreate,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    # 1. Check if user already exists
    stmt = select(User).filter(User.email == user_data.email)
    result = await db.execute(stmt)
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # 2. Extract Client IP & User Agent for abuse verification
    ip = request.headers.get("x-forwarded-for")
    if ip:
        client_ip = ip.split(",")[0].strip()
    else:
        client_ip = request.client.host if request.client else "unknown"
    
    client_ua = request.headers.get("user-agent", "unknown")
    
    # Generate unique referral code
    new_ref_code = generate_referral_code()
    # Ensure it's unique in database (loop in case of collision)
    while True:
        ref_check = await db.execute(select(User).filter(User.referral_code == new_ref_code))
        if not ref_check.scalars().first():
            break
        new_ref_code = generate_referral_code()

    # 3. Create User record
    hashed_pwd = get_password_hash(user_data.password)
    new_user = User(
        email=user_data.email,
        hashed_password=hashed_pwd,
        referral_code=new_ref_code,
        signup_ip=client_ip,
        user_agent=client_ua,
        referral_status="active"
    )
    
    # Add user to session first to get its ID generated
    db.add(new_user)
    await db.flush()

    # 4. Handle optional referral input
    if user_data.referral_code:
        # Fetch Referrer details
        referrer_stmt = select(User).filter(User.referral_code == user_data.referral_code.upper())
        referrer_res = await db.execute(referrer_stmt)
        referrer = referrer_res.scalars().first()
        
        if referrer:
            # Self referral check
            if referrer.email == new_user.email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot self-refer"
                )
            
            # IP & User Agent match abuse checking
            is_abuse = (
                (client_ip != "127.0.0.1" and client_ip != "localhost" and client_ip != "unknown") and 
                (client_ip == referrer.signup_ip)
            ) or (
                (client_ua != "unknown") and 
                (client_ua == referrer.user_agent)
            )
            
            ref_status = "flagged_abuse" if is_abuse else "active"
            if is_abuse:
                new_user.referral_status = "flagged_abuse"

            # Record in referrals log
            new_referral = Referral(
                referrer_id=referrer.id,
                referee_id=new_user.id,
                status=ref_status
            )
            db.add(new_referral)
            
            # Connect referee to referrer
            new_user.referred_by_id = referrer.id
        else:
            # In case the user enters a non-existent code, we ignore it or raise
            pass

    # 5. Initialize Wallet with 0.0 coins
    new_wallet = Wallet(
        user_id=new_user.id,
        balance=0.0
    )
    db.add(new_wallet)
    
    await db.commit()
    await db.refresh(new_user)
    return new_user

@router.post("/login", response_model=Token)
async def login(
    credentials: UserLogin,
    db: AsyncSession = Depends(get_db)
):
    # 1. Look up User
    stmt = select(User).filter(User.email == credentials.email)
    result = await db.execute(stmt)
    user = result.scalars().first()
    
    # 2. Check credentials
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # 3. Create Token
    access_token = create_access_token(data={"sub": str(user.id)})
    return {"access_token": access_token, "token_type": "bearer"}

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user
