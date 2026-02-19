"""
Bu dosya, JWT token üretimi, doğrulaması ve şifre hash işlemlerini yönetir.
bcrypt kütüphanesi doğrudan kullanılır (passlib uyumluluk sorunu nedeniyle).

Türkçe karakter desteği:
  Şifreler önce UTF-8 byte'a, ardından SHA-256 özetine çevrilir.
  Bu yöntem bcrypt'in 72 byte sınırını aşar; i, ö, ü, ğ gibi
  Latinize olmayan karakterler güvenle saklanır.
"""

from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import bcrypt
import hashlib
import base64
import os

# ─────────────────────────────────────────────────────────────────
# YAPILANDIRMA (ortam değişkenlerinden okunur)
# ─────────────────────────────────────────────────────────────────

# Gizli anahtar: production'da güçlü rastgele bir değer olmalı.
# 'openssl rand -hex 32' komutuyla üretebilirsiniz.
SECRET_KEY = os.getenv("SECRET_KEY", "cbam-mvp-super-secret-key-degistir-production")

# JWT imzalama algoritması
ALGORITHM = "HS256"

# Access token geçerlilik süresi (dakika)
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# ─────────────────────────────────────────────────────────────────
# ŞİFRE HASH İŞLEMLERİ
# ─────────────────────────────────────────────────────────────────

def _prehash(plain_password: str) -> bytes:
    """
    Şifre ön-işleme: UTF-8 → SHA-256 → base64

    Neden gerekli?
    1. Türkçe karakterler (i, ö, ü, ğ, ç, ş) UTF-8'de 2 byte yer tutar.
       'metal123çelik' gibi bir şifre 72 byte sınırını aşabilir.
    2. SHA-256 özeti her zaman 32 byte; base64 sonrası 44 ASCII karakter.
       bcrypt'in 72 byte sınırı hiçbir zaman aşılmaz.
    3. Bu yöntem 'bcrypt prehashing' adıyla yaygın kullanılan bir pratiktir.
    """
    digest = hashlib.sha256(plain_password.encode("utf-8")).digest()
    return base64.b64encode(digest)  # 44 ASCII byte → güvenli


def hash_password(plain_password: str) -> str:
    """
    Düz metin şifreyi SHA-256 ön-hash sonrası bcrypt ile hash'ler.
    Veritabanına SADECE bu hash değeri kaydedilir.

    Args:
        plain_password (str): Kullanıcının düz metin şifresi (Türkçe destekli)

    Returns:
        str: Bcrypt hash değeri (string olarak saklanır)
    """
    hashed = bcrypt.hashpw(_prehash(plain_password), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Düz metin şifreyi veritabanındaki bcrypt hash ile karşılaştırır.
    Login endpoint'inde kullanılır.

    Args:
        plain_password (str):  Kullanıcının girdiği düz şifre
        hashed_password (str): Veritabanındaki hash'lenmiş şifre

    Returns:
        bool: Şifre doğruysa True, yanlışsa False
    """
    return bcrypt.checkpw(_prehash(plain_password), hashed_password.encode("utf-8"))


# ─────────────────────────────────────────────────────────────────
# JWT TOKEN İŞLEMLERİ
# ─────────────────────────────────────────────────────────────────

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Verilen payload verisiyle bir JWT access token üretir.

    Token payload'ı 'sub' (subject) alanı olarak kullanıcı e-postasını içerir.
    'exp' alanı token'ın ne zaman süreceğini belirtir.

    Args:
        data (dict):                   Token'a gömülecek veri (ör: {"sub": "user@email.com"})
        expires_delta (timedelta|None): Geçerlilik süresi; None ise varsayılan kullanılır

    Returns:
        str: İmzalanmış JWT token string'i
    """
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})

    # Token'ı SECRET_KEY ile HS256 algoritmasıyla imzala
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Optional[str]:
    """
    JWT token'ı çözer ve içindeki kullanıcı e-postasını (sub) döner.
    Token geçersiz veya süresi dolmuşsa None döner.

    Args:
        token (str): Bearer token string'i

    Returns:
        str | None: Kullanıcı e-postası (sub) veya None
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            return None
        return email
    except JWTError:
        # Token imzası hatalı, süresi dolmuş veya yapısı bozuk
        return None
