from fastapi import APIRouter, Request

from schemas import LoginRequest, LoginResponse, RegisterRequest, RegisterResponse
from services.auth import login_user, register_user

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=RegisterResponse, status_code=201)
def register(req: RegisterRequest):
    return register_user(req)


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    client_ip = request.client.host if request.client else None
    return login_user(req, client_ip)
