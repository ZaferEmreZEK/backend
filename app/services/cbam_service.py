"""
Bu dosya, CBAM iş mantığı servis katmanıdır.
Matematiksel hesaplamalar (core/cbam_math.py) ile veritabanı işlemlerini (SQLAlchemy)
bir araya getirir. Router katmanı sadece bu servisi çağırır; iş mantığı burada kalır.

Mimari Prensibi:
  Router → Service → (Core Math + Database)
"""

from sqlalchemy.orm import Session
from app.models.process import Process
from app.models.material_flow import MaterialFlow
from app.models.material import Material
from app.core.cbam_math import PrecursorFlow, run_full_cbam_calculation
from app.schemas.cbam_schema import CBAMCalculationRequest, CBAMCalculationResponse
from fastapi import HTTPException, status


def create_material(db: Session, name: str, cn_code: str, material_type: str, unit: str) -> Material:
    """
    Veritabanına yeni bir malzeme (hammadde veya ürün) kaydı ekler.

    Args:
        db: SQLAlchemy veritabanı oturumu
        name, cn_code, material_type, unit: Malzeme bilgileri

    Returns:
        Material: Oluşturulan veritabanı nesnesi
    """
    material = Material(
        name=name,
        cn_code=cn_code,
        material_type=material_type,
        unit=unit
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material


def run_cbam_calculation_and_save(
    db: Session,
    owner_id: int,
    request: CBAMCalculationRequest
) -> CBAMCalculationResponse:
    """
    CBAM hesaplama motorunu çalıştırır ve sonuçları veritabanına kaydeder.

    Bu fonksiyon şu adımları gerçekleştirir:
      1. Gelen request'ten PrecursorFlow listesi oluşturur
      2. cbam_math.run_full_cbam_calculation() ile tüm denklemleri çalıştırır
      3. Sonuçları Process ve MaterialFlow tablolarına yazar
      4. Yanıtı CBAMCalculationResponse şemasıyla yapılandırıp döner

    Hata Yönetimi:
      - ZeroDivisionError: net_mass_produced_ton sıfırsa (SEE hesabında)
      - ValueError: Akış listesi boşsa veya değerler negatifse

    Args:
        db (Session):                    Veritabanı oturumu
        owner_id (int):                  İsteği yapan kullanıcının ID'si
        request (CBAMCalculationRequest): Kullanıcıdan gelen hesaplama isteği

    Returns:
        CBAMCalculationResponse: Hesaplama sonuçları ve raporlanabilirlik durumu

    Raises:
        HTTPException 422: Matematiksel hata durumunda (sıfıra bölme, negatif değer)
        HTTPException 404: Belirtilen material_id bulunamazsa
    """

    # ── 1. Precursor akışlarını doğrula ve math modülü için uygun formata çevir ──
    precursor_flows_math = []

    for flow_input in request.precursor_flows:
        # Material ID'nin veritabanında var olduğunu doğrula
        material = db.query(Material).filter(Material.id == flow_input.material_id).first()
        if not material:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"material_id={flow_input.material_id} ile malzeme bulunamadı. "
                    "Lütfen önce malzemeyi /materials endpoint'inden oluşturun."
                )
            )

        precursor_flows_math.append(PrecursorFlow(
            quantity_ton=flow_input.quantity_ton,
            is_actual_data=flow_input.is_actual_data,
            supplier_see_tco2e_per_ton=flow_input.supplier_see_tco2e_per_ton
        ))

    # ── 2. CBAM Matematik Motorunu Çalıştır ──
    try:
        result = run_full_cbam_calculation(
            fuel_quantity=request.fuel_quantity,
            net_calorific_value=request.net_calorific_value,
            emission_factor=request.emission_factor,
            net_mass_produced_ton=request.net_mass_produced_ton,
            precursor_flows=precursor_flows_math,
            oxidation_factor=request.oxidation_factor
        )
    except ZeroDivisionError as e:
        # Denklem 48: AL_g sıfırsa → anlamlı HTTP hata mesajı
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"SEE hesabında sıfıra bölme hatası: {str(e)}"
        )
    except ValueError as e:
        # Negatif değer, boş akış listesi gibi doğrulama hataları
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Matematiksel doğrulama hatası: {str(e)}"
        )

    # ── 3. Process Tablosuna Kaydet ──
    process = Process(
        owner_id=owner_id,
        name=request.process_name,
        reporting_period=request.reporting_period,
        net_mass_produced_ton=request.net_mass_produced_ton,
        fuel_quantity=request.fuel_quantity,
        fuel_type=request.fuel_type,
        net_calorific_value=request.net_calorific_value,
        activity_data_mj=result.activity_data_mj,
        emission_factor=request.emission_factor,
        oxidation_factor=request.oxidation_factor,
        direct_emission_tco2e=result.direct_emission_tco2e,
        see_tco2e_per_ton=result.see_tco2e_per_ton,
        report_status=result.report_status,
        gap_register_notes=result.gap_register_notes
    )
    db.add(process)
    db.flush()  # process.id'yi almak için flush (commit öncesi)

    # ── 4. MaterialFlow Kayıtlarını Kaydet ──
    for i, flow_input in enumerate(request.precursor_flows):
        flow = MaterialFlow(
            process_id=process.id,
            material_id=flow_input.material_id,
            quantity_ton=flow_input.quantity_ton,
            is_actual_data=flow_input.is_actual_data,
            supplier_see_tco2e_per_ton=flow_input.supplier_see_tco2e_per_ton,
            total_supplier_emission_tco2e=(
                flow_input.quantity_ton * flow_input.supplier_see_tco2e_per_ton
            ),
            data_source_description=flow_input.data_source_description
        )
        db.add(flow)

    # Tüm değişiklikleri tek transaction'da commit et
    db.commit()
    db.refresh(process)

    # ── 5. Yanıtı Yapılandır ve Döndür ──
    return CBAMCalculationResponse(
        process_id=process.id,
        process_name=process.name,
        reporting_period=process.reporting_period,
        activity_data_mj=result.activity_data_mj,
        direct_emission_tco2e=result.direct_emission_tco2e,
        total_supplier_emission_tco2e=result.total_supplier_emission_tco2e,
        see_tco2e_per_ton=result.see_tco2e_per_ton,
        actual_data_ratio=result.actual_data_ratio,
        report_status=result.report_status,
        gap_register_notes=result.gap_register_notes
    )


def get_process_by_id(db: Session, process_id: int, owner_id: int) -> Process:
    """
    Belirtilen ID'deki prosesi getirir. Sadece sahibi (owner) okuyabilir.

    Args:
        db: Veritabanı oturumu
        process_id: Sorgulanacak proses ID'si
        owner_id: İstekte bulunan kullanıcı ID'si

    Returns:
        Process: Bulunan proses nesnesi

    Raises:
        HTTPException 404: Proses bulunamazsa veya başka kullanıcıya aitse
    """
    process = db.query(Process).filter(
        Process.id == process_id,
        Process.owner_id == owner_id  # Başkasının projesine erişim engellenir
    ).first()

    if not process:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"process_id={process_id} bulunamadı veya bu kaynağa erişim yetkiniz yok."
        )
    return process
