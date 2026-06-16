import base64
import os
import uuid
from fastapi import APIRouter, Depends, File, Form, UploadFile, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List, Optional

from app.db.session import get_db
from app.models.models import User, Wallet, Transaction, Generation
from app.schemas.schemas import GenerationResponse
from app.core.config import settings
from app.core.security import get_current_user, check_prompt_injection, sanitize_html
from app.generation.tasks import generate_ad_creative_set

router = APIRouter(prefix="/generation", tags=["generation"])

# Max file size limit: 5MB
MAX_FILE_SIZE = 5 * 1024 * 1024

@router.post("/generate", response_model=GenerationResponse, status_code=status.HTTP_202_ACCEPTED)
async def generate_ad_creative(
    description: str = Form(""),
    image: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # 1. Input Validation & Prompt Injection Prevention
    clean_desc = sanitize_html(description.strip())
    if check_prompt_injection(clean_desc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Prompt injection detected. Request rejected."
        )

    # 2. Secure File Upload Checking
    image_b64 = None
    image_mime = None
    saved_image_url = None

    if image:
        # Validate MIME type
        if not image.content_type or not image.content_type.startswith("image/"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid file type. Only image files are allowed."
            )
        
        # Validate file size
        file_bytes = await image.read()
        if len(file_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File size exceeds the 5MB limit."
            )
            
        # Standardize Base64 encoding for background worker payload
        image_b64 = base64.b64encode(file_bytes).decode("utf-8")
        image_mime = image.content_type
        
        # Save file locally to static uploads folder
        file_ext = os.path.splitext(image.filename)[1] if image.filename else ".jpg"
        secure_filename = f"{uuid.uuid4()}{file_ext}"
        save_path = os.path.join(settings.UPLOAD_DIR, secure_filename)
        
        with open(save_path, "wb") as f:
            f.write(file_bytes)
            
        # Expose file URL path (relative to API server url structure)
        saved_image_url = f"/static/{secure_filename}"

    # 3. Cost Control / Coin Deduction check
    wallet_stmt = select(Wallet).filter(Wallet.user_id == current_user.id)
    wallet_res = await db.execute(wallet_stmt)
    wallet = wallet_res.scalars().first()
    
    if not wallet:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User wallet not found"
        )
        
    if wallet.balance < 0.1:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Insufficient balance. Please deposit coins to generate ads."
        )

    # 4. Perform Wallet deduction and log generation request in DB
    # Deduct 0.1 coin
    wallet.balance -= 0.1
    
    # Create generation placeholder
    new_generation = Generation(
        user_id=current_user.id,
        product_image_url=saved_image_url,
        description=clean_desc,
        status="pending"
    )
    db.add(new_generation)
    await db.flush()  # Generate generation UUID
    generation_id = new_generation.id

    # Create transaction log
    new_tx = Transaction(
        wallet_id=wallet.id,
        amount=-0.1,
        type="generation",
        status="completed",
        reference=str(generation_id)
    )
    db.add(new_tx)
    
    await db.commit()
    await db.refresh(new_generation)

    # 5. Enqueue background task
    generate_ad_creative_set.delay(
        generation_id=str(generation_id),
        description=clean_desc,
        image_b64=image_b64,
        image_mime=image_mime
    )

    return new_generation

@router.get("/history", response_model=List[GenerationResponse])
async def get_generation_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(Generation)
        .filter(Generation.user_id == current_user.id)
        .order_by(Generation.created_at.desc())
    )
    res = await db.execute(stmt)
    generations = res.scalars().all()
    return list(generations)

@router.get("/{generation_id}", response_model=GenerationResponse)
async def get_generation_status(
    generation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Generation).filter(
        Generation.id == generation_id,
        Generation.user_id == current_user.id
    )
    res = await db.execute(stmt)
    generation = res.scalars().first()
    
    if not generation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Generation record not found."
        )
    return generation
