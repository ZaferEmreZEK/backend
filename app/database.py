"""
Bu dosya, uygulamanın PostgreSQL veritabanı bağlantısını yönetir.
SQLAlchemy engine'i ve session factory'yi burada tanımlarız.
Tüm modeller (models/) bu modülden 'Base'i import ederek tablo tanımı yapar.

ÖNEMLİ: Şifrede '?', '!' gibi özel URL karakterleri bulunduğundan
urllib.parse.quote_plus ile encode edilir; aksi halde bağlantı URL'i patlar.
"""

from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from urllib.parse import quote_plus
import os

# -------------------------------------------------------
# Veritabanı bağlantı URL'i
#
# Şifredeki özel karakterler ('?', '!', '.', ',') URL'i bozabileceğinden
# quote_plus ile güvenli hale getirilir.
#
# Ortam değişkeni DATABASE_URL tanımlıysa onu kullanır;
# tanımlı değilse aşağıdaki yerel ayarlarla bağlantı kurar.
# -------------------------------------------------------

_DB_USER     = os.getenv("DB_USER",     "postgres")
_DB_PASSWORD = os.getenv("DB_PASSWORD", "06!?.,Admin,.?!06")  # özel karakter içeriyor
_DB_HOST     = os.getenv("DB_HOST",     "localhost")
_DB_PORT     = os.getenv("DB_PORT",     "5432")
_DB_NAME     = os.getenv("DB_NAME",     "cbam_db")

# quote_plus: boşluk → '+', '?' → '%3F', '!' → '%21' vb. dönüştürür.
_encoded_password = quote_plus(_DB_PASSWORD)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"postgresql://{_DB_USER}:{_encoded_password}@{_DB_HOST}:{_DB_PORT}/{_DB_NAME}"
)

# SQLAlchemy engine: veritabanı ile fiziksel bağlantıyı yönetir.
# 'pool_pre_ping=True' bağlantının hâlâ canlı olup olmadığını kontrol eder.
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    echo=False  # Geliştirme modunda SQL sorgularını görmek için True yapılabilir
)

# SessionLocal: her istek için ayrı bir veritabanı oturumu açar.
# 'autocommit=False' → işlemleri manuel commit etmemizi sağlar.
# 'autoflush=False'  → flush'ı biz kontrol ederiz.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base: tüm SQLAlchemy modellerinin miras alacağı temel sınıf.
Base = declarative_base()


def get_db():
    """
    FastAPI dependency injection için veritabanı oturumu üretir.
    Her HTTP isteği başında bir session açar, istek bittiğinde kapatır.
    'yield' sayesinde finally bloğu her zaman çalışır (hata olsa bile).
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
