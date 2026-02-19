"""
Bu dosya, kullanıcı kaydı ve JWT token (login) endpoint'lerini barındırır.
Güvenlik katmanı için FastAPI'nin dependency injection sistemi kullanılır.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.schemas.user_schema import UserCreate, UserResponse, LoginRequest, TokenResponse
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
    ACCESS_TOKEN_EXPIRE_MINUTES
)
from fastapi.security import OAuth2PasswordBearer

# Bu router '/auth' prefix'i ile main.py'ye kaydedilir
router = APIRouter(prefix="/auth", tags=["Kimlik Doğrulama (Auth)"])

# OAuth2 şeması: Swagger UI'da 'Authorize' butonunu aktifleştirir
# tokenUrl → login endpoint'inin tam path'i
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


# ─────────────────────────────────────────────────────────────────
# DEPENDENCY: Mevcut kullanıcıyı JWT'den çek
# ─────────────────────────────────────────────────────────────────

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
) -> User:
    """
    Her korumalı endpoint için JWT token'ından aktif kullanıcıyı çeker.
    Token geçersizse veya kullanıcı bulunamazsa 401 döner.
    Bu fonksiyon diğer router'larda da import edilerek kullanılır.
    """
    email = decode_access_token(token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Geçersiz veya süresi dolmuş token. Lütfen tekrar giriş yapın.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user = db.query(User).filter(User.email == email, User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı bulunamadı veya hesap deaktif edilmiş.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return user


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: Kayıt (Register)
# ─────────────────────────────────────────────────────────────────

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni KOBİ hesabı oluştur"
)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    """
    Yeni bir kullanıcı (KOBİ firma hesabı) oluşturur.

    - **company_name**: Şirket ticari unvanı
    - **tax_number**: Vergi numarası (sistemde benzersiz)
    - **email**: Benzersiz e-posta (login için kullanılır)
    - **password**: En az 8 karakter (bcrypt ile hash'lenir, düz metin saklanmaz)

    Aynı e-posta veya vergi numarası mevcutsa 400 hatası döner.
    """
    # E-posta tekrarı kontrolü
    if db.query(User).filter(User.email == user_data.email).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{user_data.email}' e-posta adresi zaten kayıtlı."
        )

    # Vergi numarası tekrarı kontrolü
    if db.query(User).filter(User.tax_number == user_data.tax_number).first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{user_data.tax_number}' vergi numarası zaten kayıtlı."
        )

    # Şifreyi hash'le, kullanıcıyı oluştur
    new_user = User(
        company_name=user_data.company_name,
        tax_number=user_data.tax_number,
        email=user_data.email,
        hashed_password=hash_password(user_data.password)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: Giriş / Token Al
# ─────────────────────────────────────────────────────────────────

@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Giriş yap ve JWT token al"
)
def login(login_data: LoginRequest, db: Session = Depends(get_db)):
    """
    E-posta ve şifre ile giriş yapar, başarılı olursa JWT Bearer token döner.

    Bu token'ı korumalı tüm endpoint'lerde 'Authorization: Bearer <token>'
    başlığı olarak kullanın.

    - **Swagger UI**: Sağ üstteki 'Authorize' butonuna token'ı yapıştırın.
    """
    # Kullanıcıyı e-posta ile bul
    user = db.query(User).filter(User.email == login_data.email).first()

    # Kullanıcı yok veya şifre yanlış → aynı hata mesajı (güvenlik gereği)
    if not user or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-posta veya şifre hatalı.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Hesap deaktif mi?
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu hesap deaktif edilmiştir. Lütfen yönetici ile iletişime geçin."
        )

    # JWT token üret (payload: kullanıcı e-postası)
    access_token = create_access_token(data={"sub": user.email})

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: Mevcut Kullanıcı Bilgisi (Test için)
# ─────────────────────────────────────────────────────────────────

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Giriş yapmış kullanıcının bilgilerini getir"
)
def get_me(current_user: User = Depends(get_current_user)):
    """
    Geçerli JWT token'a ait kullanıcının bilgilerini döner.
    Swagger'da test etmek için önce /auth/token ile giriş yapın.
    """
    return current_user
