"""
Bu dosya, CBAM API endpoint'lerini barındıran router katmanıdır.
İş mantığı bu dosyada DEĞİL; services/cbam_service.py dosyasındadır.
Router sadece istekleri alır, servise iletir ve yanıtı döner.

Endpoint'ler kimlik doğrulama gerektirir (JWT Bearer token).
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.cbam_schema import (
    CBAMCalculationRequest,
    CBAMCalculationResponse,
    MaterialCreate,
    MaterialResponse
)
from app.services import cbam_service
from typing import List

# Bu router '/cbam' prefix'i ile main.py'ye kaydedilir
router = APIRouter(prefix="/cbam", tags=["CBAM Emisyon Hesaplama"])


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: Malzeme Oluştur
# ─────────────────────────────────────────────────────────────────

@router.post(
    "/materials",
    response_model=MaterialResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni hammadde veya ürün tanımla"
)
def create_material(
    material_data: MaterialCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Sistemde kullanılacak bir hammadde veya ürün tanımlar.

    OSTİM MVP Örneği:
    - Giriş (PRECURSOR): `{"name": "Ham Çelik Kütük 8mm", "material_type": "PRECURSOR", "cn_code": "7207"}`
    - Çıkış (PRODUCT):   `{"name": "M6 Çelik Vida", "material_type": "PRODUCT", "cn_code": "7318"}`

    Dönen `id` değerini CBAM hesaplama isteğindeki `material_id` alanında kullanın.
    """
    return cbam_service.create_material(
        db=db,
        name=material_data.name,
        cn_code=material_data.cn_code,
        material_type=material_data.material_type,
        unit=material_data.unit
    )


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: CBAM Hesaplama → Ana Motor
# ─────────────────────────────────────────────────────────────────

@router.post(
    "/calculate",
    response_model=CBAMCalculationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="CBAM emisyon hesaplaması yap ve kaydet"
)
def calculate_emissions(
    request: CBAMCalculationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    **Ana Hesaplama Endpoint'i** — Tüm CBAM formüllerini çalıştırır.

    Bu endpoint şunları yapar:
    1. **Denklem 6** → Enerji tüketimi (AD_i = FQ_i × NCV_i)
    2. **Denklem 5/7** → Yanma emisyonu (Em_i = AD_i × EF_i × OF_i)
    3. **Tedarikçi emisyonu** toplamı
    4. **Denklem 48** → SEE hesabı (Gömülü Emisyon yoğunluğu, tCO2e/ton)
    5. **%80/20 Kuralı** → Veri kalitesi hakem kontrolü

    **`report_status` alanı kritiktir:**
    - `REPORTABLE` → Hesap AB mevzuatına göre raporlanabilir ✅
    - `NOT_REPORTABLE` → %80 gerçek veri eşiği sağlanamadı; `gap_register_notes` açıklama içerir ❌

    Sonuçlar veritabanına (Process + MaterialFlow) kaydedilir.

    ---
    **OSTİM MVP Test Senaryosu:**

    ```json
    {
      "process_name": "2024-Q4 M6 Vida Üretimi",
      "net_mass_produced_ton": 50,
      "fuel_type": "Doğalgaz",
      "fuel_quantity": 10000,
      "net_calorific_value": 0.036,
      "emission_factor": 0.0000561,
      "precursor_flows": [
        {
          "material_id": 1,
          "quantity_ton": 80,
          "is_actual_data": true,
          "supplier_see_tco2e_per_ton": 2.0,
          "data_source_description": "Tedarikçi Sertifikası TSE-2024-07"
        },
        {
          "material_id": 1,
          "quantity_ton": 20,
          "is_actual_data": false,
          "supplier_see_tco2e_per_ton": 1.89,
          "data_source_description": "AB Default Tablo - Çelik için"
        }
      ]
    }
    ```
    Bu senaryo: 80t gerçek + 20t default = %80 gerçek → `REPORTABLE` sonuç üretir.
    """
    return cbam_service.run_cbam_calculation_and_save(
        db=db,
        owner_id=current_user.id,
        request=request
    )


# ─────────────────────────────────────────────────────────────────
# ENDPOINT: Proses Sonucunu Getir
# ─────────────────────────────────────────────────────────────────

@router.get(
    "/processes/{process_id}",
    response_model=CBAMCalculationResponse,
    summary="Önceki hesaplama sonucunu getir"
)
def get_process_result(
    process_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Daha önce hesaplanmış ve kaydedilmiş bir prosesin sonuçlarını getirir.
    Sadece kendi hesaplamalarınıza erişebilirsiniz.
    """
    process = cbam_service.get_process_by_id(
        db=db,
        process_id=process_id,
        owner_id=current_user.id
    )
    return CBAMCalculationResponse(
        process_id=process.id,
        process_name=process.name,
        reporting_period=process.reporting_period,
        activity_data_mj=process.activity_data_mj or 0,
        direct_emission_tco2e=process.direct_emission_tco2e or 0,
        total_supplier_emission_tco2e=0,  # Yeniden hesap gerektirir; MVP'de basit tutuluyor
        see_tco2e_per_ton=process.see_tco2e_per_ton or 0,
        actual_data_ratio=0,
        report_status=process.report_status or "UNKNOWN",
        gap_register_notes=process.gap_register_notes or ""
    )
