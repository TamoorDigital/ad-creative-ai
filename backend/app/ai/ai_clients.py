import time
import httpx
from typing import Optional, Dict, Any
from app.core.config import settings

class GeminiClient:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.api_key}"

    def generate_ad_copy(self, description: str, image_b64: Optional[str] = None, image_mime: Optional[str] = None) -> Dict[str, Any]:
        """
        Sends description and optional base64 image to Gemini 1.5 Flash.
        Forces the model to respond in JSON matching the exact schema.
        """
        prompt = (
            "You are a world-class copywriter, direct response marketing expert, and visual designer.\n"
            "Generate conversion-focused, highly engaging ad creatives for the product details provided.\n"
            "Format the output exactly according to the requested JSON schema.\n\n"
            f"Product Description: {description}"
        )

        # Build parts list
        parts = [{"text": prompt}]
        if image_b64 and image_mime:
            parts.append({
                "inline_data": {
                    "mime_type": image_mime,
                    "data": image_b64
                }
            })

        # Structured schema definition matching Pydantic expectations
        schema = {
            "type": "OBJECT",
            "properties": {
                "headlines": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "3 benefit-driven, high-converting ad headlines"
                },
                "primary_texts": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "3 primary ad texts: 1 hook-oriented, 1 detail-oriented, 1 short-and-snappy"
                },
                "ctas": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "3 call to action options, e.g. Shop Now, Get Offer, Learn More"
                },
                "product_titles": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "3 optimized catchy product titles"
                },
                "social_captions": {
                    "type": "OBJECT",
                    "properties": {
                        "instagram": {"type": "STRING", "description": "Instagram caption with emojis and relevant hashtags"},
                        "facebook": {"type": "STRING", "description": "Facebook caption with hashtags optimized for sharing"}
                    },
                    "required": ["instagram", "facebook"]
                },
                "image_prompts": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "3 detailed prompts for FLUX image generator. They must describe the product in premium, text-free, high-end commercial photo setups (studio lighting, photorealistic, lifestyle, clean backdrops)."
                }
            },
            "required": ["headlines", "primary_texts", "ctas", "product_titles", "social_captions", "image_prompts"]
        }

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema
            }
        }

        with httpx.Client(timeout=60.0) as client:
            response = client.post(self.url, json=payload)
            response.raise_for_status()
            
            response_json = response.json()
            try:
                # Extract response text (which is a JSON string) and parse it
                candidate = response_json["candidates"][0]
                text_content = candidate["content"]["parts"][0]["text"]
                import json
                return json.loads(text_content)
            except (KeyError, IndexError, ValueError) as e:
                raise ValueError(f"Failed to parse structured JSON from Gemini response: {e}. Raw response: {response_json}")

class ReplicateClient:
    def __init__(self):
        self.token = settings.REPLICATE_API_TOKEN
        self.headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json"
        }

    def generate_image(self, prompt: str) -> str:
        """
        Submits prompt to Replicate FLUX model, polls for completion,
        and returns the generated image URL.
        """
        # Create prediction request
        url = "https://api.replicate.com/v1/models/black-forest-labs/flux-schnell/predictions"
        payload = {
            "input": {
                "prompt": prompt,
                "go_fast": True,
                "num_outputs": 1,
                "aspect_ratio": "1:1",
                "output_format": "webp"
            }
        }

        with httpx.Client(timeout=30.0) as client:
            # Step 1: Trigger prediction
            create_response = client.post(url, headers=self.headers, json=payload)
            create_response.raise_for_status()
            prediction = create_response.json()
            
            prediction_id = prediction["id"]
            poll_url = prediction["urls"]["get"]

            # Step 2: Poll prediction status until success/failure
            max_attempts = 30  # Poll up to 60 seconds (2s intervals)
            for _ in range(max_attempts):
                time.sleep(2.0)
                poll_response = client.get(poll_url, headers=self.headers)
                poll_response.raise_for_status()
                status_data = poll_response.json()
                
                status = status_data.get("status")
                if status == "succeeded":
                    output = status_data.get("output")
                    if output and len(output) > 0:
                        return output[0]
                    raise ValueError(f"Empty output array returned for prediction {prediction_id}")
                elif status in ["failed", "canceled"]:
                    error = status_data.get("error", "Unknown error")
                    raise RuntimeError(f"Replicate prediction {prediction_id} failed: {error}")
            
            raise TimeoutError(f"Image generation timed out for prediction {prediction_id}")
