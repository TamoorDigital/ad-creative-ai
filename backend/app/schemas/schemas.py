from pydantic import BaseModel, EmailStr, Field
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

# Auth Schemas
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password must be at least 6 characters long")
    referral_code: Optional[str] = Field(default=None, description="Optional referral code of the inviter")

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[UUID] = None

class UserResponse(BaseModel):
    id: UUID
    email: EmailStr
    referral_code: str
    referral_status: str
    created_at: datetime

    class Config:
        from_attributes = True

# Wallet & Transaction Schemas
class WalletResponse(BaseModel):
    balance: float
    updated_at: datetime

    class Config:
        from_attributes = True

class TransactionResponse(BaseModel):
    id: UUID
    amount: float
    type: str
    status: str
    reference: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

# Deposit Schemas
class DepositRequest(BaseModel):
    amount: float = Field(..., gt=0, description="Amount to deposit, must be greater than zero")

class DepositResponse(BaseModel):
    action_url: str
    params: Dict[str, str]

# AI Generation Schemas
class AdCopySchema(BaseModel):
    headlines: List[str]
    primary_texts: List[str]
    ctas: List[str]

class SocialCaptionsSchema(BaseModel):
    instagram: str
    facebook: str

class GenerationResponse(BaseModel):
    id: UUID
    user_id: UUID
    product_image_url: Optional[str]
    description: Optional[str]
    status: str
    error_message: Optional[str]
    ad_copy: Optional[Dict[str, Any]]
    product_titles: Optional[List[str]]
    social_captions: Optional[Dict[str, Any]]
    image_prompts: Optional[List[str]]
    generated_images: Optional[List[str]]
    created_at: datetime

    class Config:
        from_attributes = True

# Referral Schemas
class ReferralResponse(BaseModel):
    id: UUID
    referee_email: str
    status: str
    created_at: datetime

class ReferralSummary(BaseModel):
    referral_code: str
    total_referred: int
    active_referrals: int
    total_earnings: float
    referrals: List[ReferralResponse]
