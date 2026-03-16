from fastapi import APIRouter

from schemas import RegisterRequest, RegisterResponse
from services.auth import register_user

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest): 
    return register_user(req)