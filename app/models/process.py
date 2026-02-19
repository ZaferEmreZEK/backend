"""
Bu dosya, CBAM sistemindeki üretim prosesi (fırın operasyonu) tablosunu tanımlar.
Her 'Process' kaydı bir KOBİ'nin belirli bir dönemde gerçekleştirdiği
üretim sürecini temsil eder.

OSTİM MVP Senaryosu:
  - Bir proses = KOBİ'nin doğalgaz yakarak çelik kütüğü vida haline getirdiği operasyon.
  - Enerji tüketimi denklem 6 (AD_i = FQ_i * NCV_i) burada saklanır.
  - Yanma emisyonu denklem 5 & 7 (Em_i = AD_i * EF_i * OF_i) de burada hesaplanır.
"""

from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class Process(Base):
    """
    'processes' tablosu: Tesisin enerji kullanımını ve yanma verilerini tutar.
    Her proses bir kullanıcıya (firma) aittir ve birden fazla malzeme akışına sahiptir.
    """
    __tablename__ = "processes"

    # --- Birincil Anahtar ---
    id = Column(Integer, primary_key=True, index=True)

    # --- Sahip Firma (Foreign Key → users) ---
    # Hangi KOBİ'nin prosesi olduğunu belirtir.
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    # --- Proses Tanımlayıcı Bilgiler ---
    # Proses adı (ör: "2024-Q4 Vida Üretim Prosesi")
    name = Column(String(255), nullable=False)

    # Raporlama dönemi (ör: "2024-Q4", "2025-01")
    reporting_period = Column(String(50), nullable=True)

    # Üretilen net malzemenin kütlesi (AL_g): SEE hesabında payda olarak kullanılır.
    # Birim: ton | Sıfır olamaz → cbam_math.py'da sıfıra bölünme koruması var.
    net_mass_produced_ton = Column(Float, nullable=False, comment="AL_g: üretilen net ürün kütlesi (ton)")

    # --- Yakıt & Enerji Alanları (Denklem 6: AD_i = FQ_i * NCV_i) ---
    # FQ_i: Yakıt miktarı (ör: tüketilen doğalgaz miktarı, m³ veya ton)
    fuel_quantity = Column(Float, nullable=True, comment="FQ_i: Yakılan doğalgaz miktarı")

    # Yakıt türü (ör: "Doğalgaz", "LPG", "Elektrik")
    fuel_type = Column(String(100), nullable=True)

    # NCV_i: Net ısıl değer (Alt Isıl Değer) - MJ/m³ veya MJ/ton
    # Doğalgaz için varsayılan: ~36 MJ/m³
    net_calorific_value = Column(Float, nullable=True, comment="NCV_i: Net ısıl değer (MJ/birim)")

    # Hesaplanan faaliyet verisi (AD_i = FQ_i * NCV_i) - MJ cinsinden
    # Bu alan cbam_service tarafından doldurulur; formül referansı: EU Reg. Denklem 6
    activity_data_mj = Column(Float, nullable=True, comment="AD_i: Enerji tüketimi (MJ)")

    # --- Emisyon Faktörü Alanları (Denklem 5 & 7: Em_i = AD_i * EF_i * OF_i) ---
    # EF_i: Emisyon faktörü (tCO2/MJ veya tCO2/ton-yakıt)
    # Doğalgaz için varsayılan IPCC değeri: 0.0000561 tCO2/MJ
    emission_factor = Column(Float, nullable=True, comment="EF_i: Emisyon faktörü (tCO2/MJ)")

    # OF_i: Oksidasyon faktörü (makine/yanma verimliliği, genellikle 1.0)
    oxidation_factor = Column(Float, default=1.0, comment="OF_i: Oksidasyon faktörü (varsayılan 1.0)")

    # Hesaplanan doğrudan yanma emisyonu (tCO2e) - formül: Em_i = AD_i * EF_i * OF_i
    direct_emission_tco2e = Column(Float, nullable=True, comment="Em_i: Doğrudan yanma emisyonu (tCO2e)")

    # --- Hesaplama Sonucu ---
    # Karmaşık Malın Gömülü Emisyonu (SEE - Specific Embedded Emissions, tCO2e/ton)
    # = (Doğrudan Emisyon + Tedarikçi Emisyonları) / AL_g
    see_tco2e_per_ton = Column(Float, nullable=True, comment="SEE: Spesifik gömülü emisyon (tCO2e/ton)")

    # %80 kuralı sonucu: 'REPORTABLE' veya 'NOT_REPORTABLE'
    report_status = Column(String(30), nullable=True, comment="%80 kuralı sonucu")

    # Gap Register: Eksik/varsayılan veri açıklaması (NOT_REPORTABLE ise dolar)
    gap_register_notes = Column(Text, nullable=True)

    # --- Notlar ---
    notes = Column(Text, nullable=True)

    # --- Zaman Damgaları ---
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # --- İlişkiler ---
    # Sahibi olan kullanıcı (User.processes ile çift yönlü bağ)
    owner = relationship("User", back_populates="processes")

    # Bu prosese ait tüm malzeme akışları (precursor girişleri)
    material_flows = relationship("MaterialFlow", back_populates="process", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Process id={self.id} name='{self.name}' status='{self.report_status}'>"
