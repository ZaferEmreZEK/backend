"""
Bu dosya, CBAM sistemindeki kullanıcı (KOBİ hesabı) tablosunu tanımlar.
Her kullanıcı bir şirketi temsil eder; JWT ile kimlik doğrulaması yapılır.
Foreign Key ilişkileri: User → Process (bir kullanıcının birden fazla prosesi olabilir).
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    """
    'users' tablosu: Sisteme kayıtlı KOBİ firma hesaplarını tutar.
    """
    __tablename__ = "users"

    # --- Birincil Anahtar ---
    id = Column(Integer, primary_key=True, index=True)

    # --- Firma Bilgileri ---
    # Şirketin ticaret unvanı (OSTİM'deki KOBİ adı)
    company_name = Column(String(255), nullable=False)

    # Vergi numarası; sistemde benzersiz olmalı (audit için kritik)
    tax_number = Column(String(20), unique=True, nullable=False, index=True)

    # --- Auth Alanları ---
    # Giriş için kullanılacak e-posta adresi (benzersiz)
    email = Column(String(255), unique=True, nullable=False, index=True)

    # Passlib bcrypt ile hash'lenmiş şifre (plaintext asla saklanmaz)
    hashed_password = Column(String(255), nullable=False)

    # Hesap aktif mi? Deaktif hesaplar giriş yapamaz.
    is_active = Column(Boolean, default=True, nullable=False)

    # --- Zaman Damgaları ---
    # SQLAlchemy server_default ile DB tarafında otomatik doldurulur
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # --- İlişkiler (Relationships) ---
    # Bir kullanıcıya ait tüm üretim proseslerine erişim
    # 'back_populates' ile Process.owner ilişkisini tamamlar
    processes = relationship("Process", back_populates="owner", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User id={self.id} company='{self.company_name}' email='{self.email}'>"
