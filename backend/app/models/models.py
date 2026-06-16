import uuid
from sqlalchemy import Column, String, DateTime, ForeignKey, Float, JSON, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.db.session import Base

class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    referral_code = Column(String, unique=True, nullable=False, index=True)
    
    # Referral relationship setup
    referred_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    
    # Fraud prevention details
    signup_ip = Column(String, nullable=True)
    user_agent = Column(String, nullable=True)
    referral_status = Column(String, nullable=False, default="active")  # 'active', 'flagged_abuse'
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    wallet = relationship("Wallet", uselist=False, back_populates="user", cascade="all, delete-orphan")
    generations = relationship("Generation", back_populates="user", cascade="all, delete-orphan")
    
    # Self-referential relationship for referred_by
    referred_by = relationship("User", remote_side=[id])

class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), unique=True, nullable=False, index=True)
    balance = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    user = relationship("User", back_populates="wallet")
    transactions = relationship("Transaction", back_populates="wallet", cascade="all, delete-orphan")

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    wallet_id = Column(UUID(as_uuid=True), ForeignKey("wallets.id"), nullable=False, index=True)
    amount = Column(Float, nullable=False)  # positive for credit/deposit, negative for debit/generation
    type = Column(String, nullable=False)  # 'deposit', 'generation', 'referral_bonus'
    status = Column(String, nullable=False, default="pending")  # 'pending', 'completed', 'failed'
    reference = Column(String, nullable=True, index=True)  # cashmaal transaction ID (CM_TID) or generation ID
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    wallet = relationship("Wallet", back_populates="transactions")
    referral_earning = relationship("ReferralEarning", uselist=False, back_populates="transaction", cascade="all, delete-orphan")

class Generation(Base):
    __tablename__ = "generations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    product_image_url = Column(String, nullable=True)
    description = Column(String, nullable=True)
    status = Column(String, nullable=False, default="pending")  # 'pending', 'completed', 'failed'
    error_message = Column(String, nullable=True)
    
    # Generated content structures stored as JSON
    ad_copy = Column(JSON, nullable=True)  # {headlines: [], primary_texts: [], ctas: []}
    product_titles = Column(JSON, nullable=True)  # []
    social_captions = Column(JSON, nullable=True)  # {instagram: "", facebook: ""}
    image_prompts = Column(JSON, nullable=True)  # []
    generated_images = Column(JSON, nullable=True)  # []
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", back_populates="generations")

class Referral(Base):
    __tablename__ = "referrals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    referrer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    referee_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    status = Column(String, nullable=False, default="active")  # 'active', 'flagged_abuse'
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class ReferralEarning(Base):
    __tablename__ = "referral_earnings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    referrer_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    referee_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    transaction_id = Column(UUID(as_uuid=True), ForeignKey("transactions.id"), nullable=False, index=True)
    amount = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    transaction = relationship("Transaction", back_populates="referral_earning")
