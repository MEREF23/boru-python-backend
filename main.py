
import os
import requests

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")

app = FastAPI(
    title="BORU Python Service",
    description="BORU AI and Analytics Backend",
    version="2.0.0"
)

# Geliştirme aşaması için CORS.
# Yayına alırken panelinin gerçek adresiyle sınırlandıracağız.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def check_configuration():
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise HTTPException(
            status_code=500,
            detail="Supabase configuration is missing."
        )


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


@app.get("/")
def home():
    return {
        "project": "BORU",
        "status": "online",
        "version": "2.0.0"
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "BORU Python Service"
    }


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


@app.get("/knowledge/tr")
def get_turkish_knowledge(
    authorization: str = Header(default=None)
):
    user, user_token = get_authenticated_user(authorization)

    try:
        response = requests.get(
            f"{SUPABASE_URL}/rest/v1/boru_knowledge_tr",
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {user_token}"
            },
            params={
                "select": "id,phrase,response,keywords,category",
                "is_active": "eq.true",
                "limit": "20"
            },
            timeout=15
        )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Knowledge table request failed.",
                    "supabase_status": response.status_code,
                    "supabase_response": response.text[:500]
                }
            )

        records = response.json()

        return {
            "status": "success",
            "user_id": user["id"],
            "count": len(records),
            "items": records
        }

    except requests.RequestException:
        raise HTTPException(
            status_code=502,
            detail="Could not connect to Supabase database."
        )
