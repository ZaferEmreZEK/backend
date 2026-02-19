"""
Bu dosya, CBAM hesaplama isteği ve sonuç yanıtları için
Pydantic V2 şemalarını tanımlar. Request şemaları kullanıcıdan gelen
veriyi validate eder; Response şemaları hesaplama motorunun çıktısını yapılandırır.
"""

from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
from enum import Enum


# ─────────────────────────────────────────────────────────────────
# ÖNCÜL MADDE AKIŞI (PrecursorFlow) ŞEMALARI
# ─────────────────────────────────────────────────────────────────

class PrecursorFlowInput(BaseModel):
    """
    Bir öncül madde akışı için kullanıcı giriş verisi.
    Bu şemayı dolduran KOBİ, tedarikçiden aldığı hammaddeyi tanımlar.
    """
    material_id: int = Field(..., description="Hangi hammadde? (Material tablosundaki ID)")
    quantity_ton: float = Field(..., gt=0, description="Kullanılan miktar (ton, sıfırdan büyük)")
    is_actual_data: bool = Field(
        ...,
        description=(
            "True = Gerçek ölçüm/tedarikçi belgesiyle doğrulanmış veri. "
            "False = AB varsayılan değeri kullanıldı. "
            "Bu alan %80 Kuralı denetiminde kullanılır."
        )
    )
    supplier_see_tco2e_per_ton: float = Field(
        ...,
        ge=0,
        description="Tedarikçinin bildirdiği SEE değeri (tCO2e/ton); yoksa AB default kullanılır"
    )
    data_source_description: Optional[str] = Field(
        None,
        description="Audit için veri kaynağı açıklaması (ör: 'Fatura No: INV-2024-042')"
    )


class PrecursorFlowResponse(BaseModel):
    """
    Kaydedilen bir öncül madde akışının yanıt şeması.
    """
    id: int
    material_id: int
    quantity_ton: float
    is_actual_data: bool
    supplier_see_tco2e_per_ton: Optional[float]
    total_supplier_emission_tco2e: Optional[float]
    data_source_description: Optional[str]

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────
# CBAM HESAPLAMA İSTEĞİ ŞEMASI
# ─────────────────────────────────────────────────────────────────

class CBAMCalculationRequest(BaseModel):
    """
    Tam CBAM hesaplama isteği. Bu şema hem proses verilerini
    hem de tüm öncül madde akışlarını bir arada taşır.

    OSTİM MVP Senaryosu:
      KOBİ bu şemayı doldurarak: doğalgaz tüketimini, ürettiği
      vida miktarını ve aldığı çelik kütük verilerini bildirir.
    """
    # Proses tanımlayıcıları
    process_name: str = Field(..., min_length=2, description="Proses adı (ör: '2024-Q4 Vida Üretimi')")
    reporting_period: Optional[str] = Field(None, description="Raporlama dönemi (ör: '2024-Q4')")

    # Üretim çıktısı (AL_g) — SEE paydasıdır
    net_mass_produced_ton: float = Field(
        ...,
        gt=0,
        description="Üretilen net ürün kütlesi — AL_g (ton). SEE hesabında payda olarak kullanılır."
    )

    # Yakıt / Enerji verileri (Denklem 6)
    fuel_type: Optional[str] = Field("Doğalgaz", description="Yakıt türü")
    fuel_quantity: float = Field(
        ...,
        gt=0,
        description="FQ_i: Yakıt miktarı (m³ veya ton)"
    )
    net_calorific_value: float = Field(
        ...,
        gt=0,
        description="NCV_i: Alt ısıl değer (MJ/m³ veya MJ/ton). Doğalgaz için ~36 MJ/m³"
    )

    # Emisyon faktörleri (Denklem 5 & 7)
    emission_factor: float = Field(
        ...,
        gt=0,
        description="EF_i: Emisyon faktörü (tCO2/MJ). Doğalgaz için IPCC değeri: ~0.0000561"
    )
    oxidation_factor: float = Field(
        default=1.0,
        gt=0,
        le=1.0,
        description="OF_i: Oksidasyon faktörü (makine verimliliği, varsayılan: 1.0)"
    )

    # Öncül madde akışları
    precursor_flows: List[PrecursorFlowInput] = Field(
        ...,
        min_length=1,
        description="Prosese giren tüm öncül madde akışları (en az 1 kayıt)"
    )

    @field_validator("precursor_flows")
    @classmethod
    def validate_flows_not_empty(cls, v):
        """En az bir akış olduğunu doğrula."""
        if len(v) == 0:
            raise ValueError("En az bir öncül madde akışı (precursor_flow) girilmelidir.")
        return v


# ─────────────────────────────────────────────────────────────────
# CBAM HESAPLAMA SONUÇ ŞEMASI
# ─────────────────────────────────────────────────────────────────

class CBAMCalculationResponse(BaseModel):
    """
    CBAM hesaplama motoru çıktısı. Bu şema KOBİ'ye, auditöre
    ve raporlama sistemine dönen nihai sonucu yapılandırır.
    """
    process_id: int
    process_name: str
    reporting_period: Optional[str]

    # --- Denklem 6 Sonucu ---
    activity_data_mj: float = Field(description="AD_i: Enerji tüketimi (MJ) — Denklem 6")

    # --- Denklem 5/7 Sonucu ---
    direct_emission_tco2e: float = Field(description="Em_i: Doğrudan yanma emisyonu (tCO2e) — Denklem 5/7")

    # --- Tedarikçi Emisyonu ---
    total_supplier_emission_tco2e: float = Field(description="Toplam tedarikçi emisyonu (tCO2e)")

    # --- Denklem 48 Sonucu: SEE ---
    see_tco2e_per_ton: float = Field(description="SEE: Spesifik Gömülü Emisyon (tCO2e/ton) — Denklem 48")

    # --- %80 Kuralı Sonucu ---
    actual_data_ratio: float = Field(description="Gerçek veri oranı (0.0 – 1.0)")
    report_status: str = Field(description="'REPORTABLE' veya 'NOT_REPORTABLE'")
    gap_register_notes: str = Field(description="NOT_REPORTABLE ise eksiklik açıklaması")

    model_config = {"from_attributes": True}


# ─────────────────────────────────────────────────────────────────
# MATERIAL ŞEMALARI
# ─────────────────────────────────────────────────────────────────

class MaterialCreate(BaseModel):
    """Yeni hammadde / ürün oluşturma isteği."""
    name: str = Field(..., min_length=2, description="Malzeme adı")
    cn_code: Optional[str] = Field(None, description="CN Gümrük Tarife Kodu")
    material_type: str = Field(..., description="'PRECURSOR' veya 'PRODUCT'")
    unit: str = Field(default="ton", description="Ölçü birimi")


class MaterialResponse(BaseModel):
    """Malzeme yanıt şeması."""
    id: int
    name: str
    cn_code: Optional[str]
    material_type: str
    unit: str

    model_config = {"from_attributes": True}
