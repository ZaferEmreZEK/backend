"""
Bu dosya, FastAPI uygulamasının giriş noktasıdır (entry point).
Tüm router'lar buraya kaydedilir, uygulama meta bilgileri burada tanımlanır.
Veritabanı tablolarının otomatik oluşturulması da bu dosyadan tetiklenir.

Çalıştırma: uvicorn app.main:app --reload
             Swagger UI: http://localhost:8000/docs
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import engine, Base

# Tüm model sınıflarını import et → Base.metadata.create_all() bunları görsün
from app.models import User, Material, Process, MaterialFlow  # noqa: F401

# Router katmanlarını import et
from app.routers import auth, cbam

# ─────────────────────────────────────────────────────────────────
# VERİTABANI TABLOLARINI OLUŞTUR
# (Geliştirme aşamasında; production'da Alembic migration kullanılmalı)
# ─────────────────────────────────────────────────────────────────
Base.metadata.create_all(bind=engine)

# ─────────────────────────────────────────────────────────────────
# FASTAPI UYGULAMA TANIMI
# ─────────────────────────────────────────────────────────────────
app = FastAPI(
    title="CBAM Compliance Bundle API",
    description=(
        "## OSTİM KOBİ'leri için AB CBAM Emisyon Uyum Motoru\n\n"
        "Bu API, Avrupa Birliği CBAM (Sınırda Karbon Düzenlemesi) kapsamındaki "
        "ihracatçı KOBİ'lerin emisyon hesaplamalarını, veri kalitesi denetimini "
        "(%80/20 Kuralı) ve audit-ready raporlamayı destekler.\n\n"
        "### Hızlı Başlangıç:\n"
        "1. `POST /auth/register` → Firma hesabı oluştur\n"
        "2. `POST /auth/token` → JWT token al ve 'Authorize' butonuna gir\n"
        "3. `POST /cbam/materials` → Hammadde/ürün tanımla (ID'yi not al)\n"
        "4. `POST /cbam/calculate` → Emisyon hesapla ve %80 kuralını denetle"
    ),
    version="0.1.0-mvp",
    contact={
        "name": "OSTİM CBAM Projesi",
        "email": "cbam@ostim.com.tr"
    },
    # OpenAPI şemasını Swagger UI'da JWT destekleyecek şekilde yapılandır
    swagger_ui_parameters={"persistAuthorization": True}
)

# ─────────────────────────────────────────────────────────────────
# CORS MIDDLEWARE
# (Frontend henüz yok; ileride eklenecek frontend için hazır)
# ─────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",      # React/Next.js geliştirme sunucusu
        "http://127.0.0.1:3000",      # Aynı origin'in IP adresi formu
        "http://localhost:8000",      # Swagger UI kendi kendine test
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────────────────────────
# ROUTER KAYITLARI
# ─────────────────────────────────────────────────────────────────

# Kimlik doğrulama endpoint'leri: /auth/register, /auth/token, /auth/me
app.include_router(auth.router)

# CBAM hesaplama endpoint'leri: /cbam/materials, /cbam/calculate, /cbam/processes/{id}
app.include_router(cbam.router)


# ─────────────────────────────────────────────────────────────────
# SAĞLIK KONTROLÜ (Health Check)
# ─────────────────────────────────────────────────────────────────

@app.get("/", tags=["Sistem"], summary="API sağlık kontrolü")
def health_check():
    """
    API'nin ayakta olup olmadığını kontrol eder.
    Deploy kontrolleri ve monitoring araçları bu endpoint'i kullanabilir.
    """
    return {
        "status": "online",
        "mesaj": "CBAM Compliance Bundle API çalışıyor.",
        "versiyon": "0.1.0-mvp",
        "swagger_ui": "/docs",
        "openapi_json": "/openapi.json"
    }
