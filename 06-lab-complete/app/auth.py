"""API Key authentication: header X-API-Key phải trùng AGENT_API_KEY, thiếu/sai → 401."""
import secrets

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.config import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def verify_api_key(api_key: str = Security(api_key_header)) -> str:
    """Dependency cho FastAPI — dùng trong /ask: Depends(verify_api_key)."""
    # Key rỗng trên server = chưa cấu hình → từ chối mọi request
    if not api_key or not settings.agent_api_key or \
            not secrets.compare_digest(api_key, settings.agent_api_key):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    return api_key
