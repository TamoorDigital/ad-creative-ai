import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.core.celery_app import celery_app
from app.db.session import get_sync_db
from app.models.models import Generation, Wallet, Transaction
from app.ai.ai_clients import GeminiClient, ReplicateClient

logger = logging.getLogger(__name__)

@celery_app.task(name="app.generation.tasks.generate_ad_creative_set", bind=True, max_retries=1)
def generate_ad_creative_set(
    self,
    generation_id: str,
    description: str,
    image_b64: Optional[str] = None,
    image_mime: Optional[str] = None
):
    """
    Background worker pipeline.
    1. Calls Gemini Flash to generate ad copy structured JSON + 3 image prompts.
    2. Runs 3 FLUX image predictions concurrently using ThreadPoolExecutor.
    3. Saves results in PostgreSQL database.
    4. If any step fails, refunds the 1.0 coin back to user's wallet.
    """
    logger.info(f"Starting ad generation pipeline for ID: {generation_id}")
    
    # Get standard sync DB session helper
    db_generator = get_sync_db()
    db = next(db_generator)
    
    generation = db.query(Generation).filter(Generation.id == generation_id).first()
    if not generation:
        logger.error(f"Generation task failed: Record {generation_id} not found in database.")
        return

    try:
        # Step 1: Initialize Gemini client and fetch copies + visual prompts
        gemini = GeminiClient()
        structured_data = gemini.generate_ad_copy(
            description=description,
            image_b64=image_b64,
            image_mime=image_mime
        )
        
        headlines = structured_data.get("headlines", [])
        primary_texts = structured_data.get("primary_texts", [])
        ctas = structured_data.get("ctas", [])
        product_titles = structured_data.get("product_titles", [])
        social_captions = structured_data.get("social_captions", {"instagram": "", "facebook": ""})
        image_prompts = structured_data.get("image_prompts", [])

        # Validate that we got 3 prompts
        if len(image_prompts) < 3:
            # Pad prompts if model generated fewer
            while len(image_prompts) < 3:
                image_prompts.append(f"Product display photoshoot based on: {description}")
        
        # Save intermediate step text outputs
        generation.ad_copy = {
            "headlines": headlines,
            "primary_texts": primary_texts,
            "ctas": ctas
        }
        generation.product_titles = product_titles
        generation.social_captions = social_captions
        generation.image_prompts = image_prompts
        db.flush()

        # Step 2: Initialize Replicate Client and generate 3 images in parallel
        replicate = ReplicateClient()
        generated_images = [None] * 3

        def task_gen_image(index: int, prompt_text: str):
            logger.info(f"Triggering FLUX image generation {index + 1}/3 with prompt: {prompt_text[:60]}")
            img_url = replicate.generate_image(prompt_text)
            generated_images[index] = img_url

        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = []
            for idx, prompt in enumerate(image_prompts[:3]):
                futures.append(executor.submit(task_gen_image, idx, prompt))
            
            # Wait for all images to render
            for fut in futures:
                fut.result()

        # Step 3: Complete Generation Record
        generation.generated_images = generated_images
        generation.status = "completed"
        db.commit()
        logger.info(f"Ad generation pipeline succeeded for ID: {generation_id}")

    except Exception as e:
        db.rollback()
        error_msg = str(e)
        logger.exception(f"Error executing AI generation pipeline: {error_msg}")
        
        # Step 4: Refund Wallet & Log Failed State
        try:
            # Fetch user wallet to refund coin
            wallet = db.query(Wallet).filter(Wallet.user_id == generation.user_id).first()
            if wallet:
                # Refund 0.1 coin
                wallet.balance += 0.1
                
                # Log refund transaction
                refund_tx = Transaction(
                    wallet_id=wallet.id,
                    amount=0.1,
                    type="deposit",  # Classify as credit transaction
                    status="completed",
                    reference=f"refund_{generation_id}"
                )
                db.add(refund_tx)
                
            # Update generation status to failed
            generation.status = "failed"
            generation.error_message = error_msg
            db.commit()
            logger.info(f"Deducted coin has been successfully refunded for failed generation {generation_id}")
        except Exception as refund_err:
            db.rollback()
            logger.critical(f"CRITICAL: Failed to refund wallet for generation {generation_id}: {refund_err}")
    finally:
        db.close()
