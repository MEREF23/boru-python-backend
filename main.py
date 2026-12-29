
import os
import requests

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

# =========================================
# CONFIGURATION
# =========================================

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "")

CLOUDFLARE_MODEL = "@cf/zai-org/glm-4.7-flash"

app = FastAPI(
    title="BORU Python Service",
    description="BORU AI and Analytics Backend",
    version="3.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================================
# REQUEST MODELS
# =========================================

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


# =========================================
# CONFIGURATION CHECK
# =========================================

def check_configuration():
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise HTTPException(
            status_code=500,
            detail="Supabase configuration is missing."
        )


def check_ai_configuration():
    if not CLOUDFLARE_ACCOUNT_ID or not CLOUDFLARE_API_TOKEN:
        raise HTTPException(
            status_code=500,
            detail="Cloudflare AI configuration is missing."
        )


# =========================================
# SUPABASE AUTHENTICATION
# =========================================

def get_authenticated_user(authorization: str):
    check_configuration()

    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Authorization token is required."
        )

    parts = authorization.split(" ", 1)

    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid Bearer token format."
        )

    user_token = parts[1]

    try:
        response = requests.get(
            f"{SUPABASE_URL}/auth/v1/user",
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {user_token}"
            },
            timeout=15
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=401,
                detail="Supabase user authentication failed."
            )

        user = response.json()

        if not user.get("id"):
            raise HTTPException(
                status_code=401,
                detail="User identity could not be verified."
            )

        return user, user_token

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Supabase authentication service unavailable."
        )


# =========================================
# KNOWLEDGE BASE
# =========================================

def get_knowledge_records(user_token: str):
    try:
        response = requests.get(
            f"{SUPABASE_URL}/rest/v1/boru_knowledge_tr",
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {user_token}"
            },
            params={
                "select": "phrase,response,keywords,category",
                "is_active": "eq.true",
                "limit": "20"
            },
            timeout=15
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail="BORU knowledge database request failed."
            )

        return response.json()

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to BORU knowledge database."
        )


# =========================================
# CLOUDFLARE AI
# =========================================

def generate_ai_response(message: str, knowledge_records: list):

    check_ai_configuration()

    knowledge_context = "\n".join(
        [
            (
                f"İfade: {item['phrase']}\n"
                f"Cevap: {item['response']}\n"
                f"Kategori: {item.get('category', 'general')}"
            )
            for item in knowledge_records
        ]
    )

    if not knowledge_context:
        knowledge_context = "Henüz kayıtlı bilgi bulunmuyor."

    system_prompt = f"""
Sen BÖRÜ adlı kişisel yapay zekâ asistanısın.

Görevlerin:
- Kullanıcıyla Türkçe ve doğal konuş.
- Açık, anlaşılır ve yardımcı cevaplar ver.
- Bilmediğin bilgileri uydurma.
- Kullanıcının sorusunu doğru anlamaya çalış.
- Gereksiz uzun cevaplardan kaçın.

BÖRÜ BİLGİ TABANI:

{knowledge_context}

Bilgi tabanındaki kayıtları gerektiğinde kullan.
Kayıtları kullanıcıya doğal bir dille aktar.
"""

    endpoint = (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{CLOUDFLARE_ACCOUNT_ID}/ai/run/{CLOUDFLARE_MODEL}"
    )

    try:
        response = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}",
                "Content-Type": "application/json"
            },
            json={
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
                    },
                    {
                        "role": "user",
                        "content": message
                    }
                ],
                "max_tokens": 700,
                "temperature": 0.6
            },
            timeout=90
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Cloudflare AI request failed.",
                    "cloudflare_status": response.status_code,
                    "cloudflare_response": response.text[:1000]
                }
            )

        result = response.json()

        if not result.get("success", False):
            raise HTTPException(
                status_code=502,
                detail="Cloudflare AI could not generate a response."
            )

        ai_result = result.get("result", {})

        answer = ai_result.get("response")

        if not answer and ai_result.get("choices"):
            answer = (
                ai_result["choices"][0]
                .get("message", {})
                .get("content")
            )

        if not answer:
            raise HTTPException(
                status_code=502,
		detail={
			"message": "AI response format was not recognized.",
            		"cloudflare_result": result
		}
            )

        return answer

    except requests.Timeout:
        raise HTTPException(
            status_code=504,
            detail="Cloudflare AI request timed out."
        )

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to Cloudflare AI."
        )


# =========================================
# BASIC ROUTES
# =========================================

@app.get("/")
def home():
    return {
        "project": "BORU",
        "status": "online",
        "version": "3.0.0"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "BORU Python Service"
    }


# =========================================
# AUTH CHECK
# =========================================

@app.get("/auth-check")
def auth_check(
    authorization: str = Header(default=None)
):
    user, _ = get_authenticated_user(authorization)

    return {
        "status": "authenticated",
        "user_id": user["id"],
        "message": "BORU user authentication successful."
    }


# =========================================
# TURKISH KNOWLEDGE
# =========================================

@app.get("/knowledge/tr")
def get_turkish_knowledge(
    authorization: str = Header(default=None)
):
    user, user_token = get_authenticated_user(authorization)

    records = get_knowledge_records(user_token)

    return {
        "status": "success",
        "user_id": user["id"],
        "count": len(records),
        "items": records
    }


# =========================================
# BORU AI CHAT
# =========================================

@app.post("/ai/chat")
def ai_chat(
    request: ChatRequest,
    authorization: str = Header(default=None)
):
    user, user_token = get_authenticated_user(authorization)

    knowledge_records = get_knowledge_records(user_token)

    answer = generate_ai_response(
        request.message,
        knowledge_records
    )

    return {
        "status": "success",
        "user_id": user["id"],
        "message": request.message,
        "answer": answer,
        "knowledge_records_used": len(knowledge_records),
        "model": CLOUDFLARE_MODEL
    }
