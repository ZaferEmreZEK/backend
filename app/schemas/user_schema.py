"""
Bu dosya, kullanıcı (User) ve kimlik doğrulaması için
Pydantic V2 request/response şemalarını tanımlar.
Request şemaları (yazılabilir) ile Response şemaları (okunabilir) birbirinden ayrılır.
"""

from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from datetime import datetime


# ─────────────────────────────────────────────────────────────────
# USER ŞEMALARI
# ─────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    """
    Yeni kullanıcı oluşturma isteği (POST /auth/register).
    Kullanıcının gönderdiği veridir; şifre düz metin olarak alınır,
    asla bu haliyle veritabanına yazılmaz.
    """
    company_name: str = Field(..., min_length=2, max_length=255, description="Şirket ticaret unvanı")
    tax_number: str = Field(..., min_length=10, max_length=20, description="Vergi numarası (10 hane)")
    email: EmailStr = Field(..., description="Giriş için kullanılacak e-posta adresi")
    password: str = Field(..., min_length=8, description="Düz metin şifre (en az 8 karakter)")


class UserResponse(BaseModel):
    """
    Kullanıcı verisi dönerken kullanılan şema.
    'hashed_password' asla dışarıya verilmez.
    """
    id: int
    company_name: str
    tax_number: str
    email: str
    is_active: bool
    created_at: Optional[datetime] = None

    # Pydantic V2'de ORM entegrasyonu için
    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────
# AUTH / TOKEN ŞEMALARI
# ─────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    """
    Login isteği (POST /auth/token).
    OAuth2PasswordRequestForm yerine açık şema kullanıyoruz (daha okunabilir).
    """
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """
    Başarılı login sonrasında dönen JWT token yanıtı.
    """
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
