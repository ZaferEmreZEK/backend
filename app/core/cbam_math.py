"""
Bu dosya, CBAM (Sınırda Karbon Düzenlemesi) matematiksel formüllerinin
çalıştırıldığı çekirdek (core) katmandır.

Avrupa Birliği Yönetmeliği referansları:
  - Denklem 6  : Enerji tüketimi (Activity Data) hesabı
  - Denklem 5/7: Yanma kaynaklı doğrudan emisyon hesabı
  - Denklem 48 : Karmaşık Mal Spesifik Gömülü Emisyon (SEE) hesabı
  - %80/20 Kuralı: Veri kalitesi hakem kontrolü

NOT: Bu modülde SADECE saf fonksiyonlar bulunur (side-effect yok).
     Veritabanı işlemleri 'services/' katmanında yapılır.
"""

from dataclasses import dataclass
from typing import List


# ─────────────────────────────────────────────────────────────────
# VERİ YAPILARI (basit dataclass'lar, Pydantic bağımlılığı yok)
# ─────────────────────────────────────────────────────────────────

@dataclass
class PrecursorFlow:
    """
    Bir prosese giren tek bir öncül madde akışının verilerini tutar.
    Bu yapı cbam_math fonksiyonlarına parametre olarak geçirilir.
    """
    quantity_ton: float           # Bu akıştaki öncül madde miktarı (ton)
    is_actual_data: bool          # True=gerçek ölçüm, False=varsayılan değer
    supplier_see_tco2e_per_ton: float  # Tedarikçinin bildirdiği SEE (tCO2e/ton)


@dataclass
class CBAMCalculationResult:
    """
    Tüm hesaplama motoru çıktısını tek bir nesne olarak döner.
    Bu nesne doğrudan JSON'a dönüştürülebilir.
    """
    activity_data_mj: float            # AD_i = FQ_i * NCV_i
    direct_emission_tco2e: float       # Em_i = AD_i * EF_i * OF_i
    total_supplier_emission_tco2e: float  # Σ (qty_ton * supplier_see)
    see_tco2e_per_ton: float           # SEE = (Em_i + Σsupplier_em) / AL_g
    actual_data_ratio: float           # Gerçek veri oranı (0.0 – 1.0)
    report_status: str                 # "REPORTABLE" veya "NOT_REPORTABLE"
    gap_register_notes: str            # Eksikse boş string döner


# ─────────────────────────────────────────────────────────────────
# DENKLEM 6: FAALİYET VERİSİ (ACTIVITY DATA)
# ─────────────────────────────────────────────────────────────────

def calculate_activity_data(fuel_quantity: float, net_calorific_value: float) -> float:
    """
    AB Yönetmeliği Denklem 6'ya göre enerji tüketimini (Activity Data) hesaplar.

    Formül : AD_i = FQ_i * NCV_i
    Birimler: FQ_i  = Yakıt miktarı (m³ veya ton)
              NCV_i = Alt ısıl değer (MJ/m³ veya MJ/ton)
              AD_i  = Enerji tüketimi (MJ)

    OSTİM Senaryosu:
      Fırında 10.000 m³ doğalgaz yanıyorsa ve NCV = 36 MJ/m³ ise
      AD_i = 10.000 * 36 = 360.000 MJ

    Args:
        fuel_quantity (float):       FQ_i - Yakıt miktarı
        net_calorific_value (float): NCV_i - Alt ısıl değer

    Returns:
        float: AD_i - Enerji tüketimi (MJ)

    Raises:
        ValueError: Girdi değerleri negatifse hata fırlatır.
    """
    if fuel_quantity < 0 or net_calorific_value < 0:
        raise ValueError(
            f"Yakıt miktarı ({fuel_quantity}) ve ısıl değer ({net_calorific_value}) "
            "negatif olamaz. Lütfen girdi verilerini kontrol edin."
        )
    return fuel_quantity * net_calorific_value


# ─────────────────────────────────────────────────────────────────
# DENKLEM 5 & 7: YANMA KAYNAKLI DOĞRUDAN EMİSYON
# ─────────────────────────────────────────────────────────────────

def calculate_direct_emission(
    activity_data_mj: float,
    emission_factor: float,
    oxidation_factor: float = 1.0
) -> float:
    """
    AB Yönetmeliği Denklem 5 & 7'ye göre yanma kaynaklı doğrudan emisyonu hesaplar.

    Formül : Em_i = AD_i * EF_i * OF_i
    Birimler: AD_i  = Enerji tüketimi (MJ)
              EF_i  = Emisyon faktörü (tCO2/MJ)
                      → Doğalgaz için IPCC varsayılanı: ~0.0000561 tCO2/MJ
              OF_i  = Oksidasyon faktörü (makine verimliliği, varsayılan: 1.0)
              Em_i  = Doğrudan yanma emisyonu (tCO2e)

    OSTİM Senaryosu:
      AD_i=360.000 MJ, EF_i=0.0000561 tCO2/MJ, OF_i=1.0
      Em_i = 360.000 * 0.0000561 * 1.0 = 20.196 tCO2e

    Args:
        activity_data_mj (float): AD_i - Enerji tüketimi (MJ)
        emission_factor (float):  EF_i - Emisyon faktörü (tCO2/MJ)
        oxidation_factor (float): OF_i - Oksidasyon faktörü (varsayılan 1.0)

    Returns:
        float: Em_i - Doğrudan yanma emisyonu (tCO2e)

    Raises:
        ValueError: Değerler negatifse hata fırlatır.
    """
    if emission_factor < 0 or oxidation_factor < 0:
        raise ValueError(
            "Emisyon faktörü ve oksidasyon faktörü negatif olamaz."
        )
    return activity_data_mj * emission_factor * oxidation_factor


# ─────────────────────────────────────────────────────────────────
# TEDARİKÇİ EMİSYONU TOPLAMI
# ─────────────────────────────────────────────────────────────────

def calculate_total_supplier_emission(flows: List[PrecursorFlow]) -> float:
    """
    Tüm öncül madde akışlarının tedarikçi kaynaklı emisyon toplamını hesaplar.

    Formül: Σ (quantity_ton_i * supplier_see_i)

    Her bir akış için: tedarikçinin bildirdiği SEE değerini kullanarak
    o akışın toplam emisyon katkısını (tCO2e) hesaplar ve toplar.

    Args:
        flows (List[PrecursorFlow]): Prosese giren tüm öncül madde akışları

    Returns:
        float: Toplam tedarikçi emisyonu (tCO2e)
    """
    total = 0.0
    for flow in flows:
        # Her akış: qty(ton) * SEE(tCO2e/ton) = o akışın toplam emisyonu
        total += flow.quantity_ton * flow.supplier_see_tco2e_per_ton
    return total


# ─────────────────────────────────────────────────────────────────
# DENKLEM 48: KARMAŞIK MAL SPESİFİK GÖMÜLÜ EMİSYON (SEE)
# ─────────────────────────────────────────────────────────────────

def calculate_see(
    direct_emission_tco2e: float,
    total_supplier_emission_tco2e: float,
    net_mass_produced_ton: float
) -> float:
    """
    AB Yönetmeliği Denklem 48'e göre Karmaşık Mal Spesifik Gömülü Emisyonu (SEE)
    hesaplar. Bu formül tesis emisyonunu ve tedarikçi verilerini birleştirerek
    nihai ürünün karbon yoğunluğunu tCO2e/ton cinsinden verir.

    Formül : SEE_g = (Em_i + Σsupplier_em) / AL_g
    Birimler: Em_i               = Tesisin doğrudan yanma emisyonu (tCO2e)
              Σsupplier_em       = Tedarikçilerden gelen toplam emisyon (tCO2e)
              AL_g               = Üretilen net ürün kütlesi (ton)
              SEE_g              = Gömülü emisyon yoğunluğu (tCO2e/ton)

    OSTİM Senaryosu:
      Em_i=20.196, Σsupplier=150.0, AL_g=50 ton vida
      SEE = (20.196 + 150.0) / 50 = 3.404 tCO2e/ton

    Args:
        direct_emission_tco2e (float):       Em_i - Yanma emisyonu
        total_supplier_emission_tco2e (float): Tedarikçi emisyon toplamı
        net_mass_produced_ton (float):       AL_g - Üretilen net ürün (ton)

    Returns:
        float: SEE değeri (tCO2e/ton)

    Raises:
        ZeroDivisionError: net_mass_produced_ton sıfır veya negatifse.
                           Bu hata kasıtlı olarak yükseltilir ve
                           cbam_service katmanında yakalanır.
    """
    # SIFIRA BÖLÜNME KORUMASI: Sıfır veya negatif üretim miktarı geçersizdir.
    if net_mass_produced_ton <= 0:
        raise ZeroDivisionError(
            f"Üretilen net ürün kütlesi (AL_g) sıfır veya negatif olamaz. "
            f"Girilen değer: {net_mass_produced_ton} ton. "
            "Lütfen 'net_mass_produced_ton' alanını kontrol edin."
        )

    toplam_emisyon = direct_emission_tco2e + total_supplier_emission_tco2e
    return toplam_emisyon / net_mass_produced_ton


# ─────────────────────────────────────────────────────────────────
# %80/20 KURALI: HAKEM KONTROLÜ (EN ÖNEMLİ FONKSİYON)
# ─────────────────────────────────────────────────────────────────

def check_eighty_percent_rule(flows: List[PrecursorFlow]) -> tuple[float, str, str]:
    """
    AB CBAM Yönetmeliği %80/20 Kuralına göre veri kalitesi denetimi yapar.

    KURAL:
      Sisteme giren öncül maddelerin en az %80'i 'is_actual_data=True'
      (gerçek ölçüm verisi) OLMAK ZORUNDADIR.
      Kullanıcı %20'den fazla varsayılan/default değer girdiyse:
        → report_status = "NOT_REPORTABLE"
        → gap_register_notes = Eksiklik açıklaması
      Aksi halde:
        → report_status = "REPORTABLE"

    Hesaplama:
      actual_ratio = Σ(gerçek_veri_akışlarının kütlesi) / Σ(tüm akışların kütlesi)

    Args:
        flows (List[PrecursorFlow]): Prosese giren tüm öncül madde akışları

    Returns:
        tuple:
          - actual_ratio (float): Gerçek veri oranı (0.0 – 1.0)
          - report_status (str): "REPORTABLE" veya "NOT_REPORTABLE"
          - gap_register_notes (str): Eksiklik varsa açıklama metni

    Raises:
        ValueError: Hiç akış yoksa veya toplam kütle sıfırsa.
    """
    # Akış listesi boşsa hesap yapılamaz
    if not flows:
        raise ValueError(
            "Öncül madde akışı bulunamadı. "
            "En az bir MaterialFlow kaydı girilmiş olmalıdır."
        )

    # Toplam kütle ve gerçek veri kütlesini hesapla
    total_mass = sum(f.quantity_ton for f in flows)
    actual_mass = sum(f.quantity_ton for f in flows if f.is_actual_data)

    # Toplam kütle sıfırsa bölme hatası
    if total_mass <= 0:
        raise ValueError(
            f"Tüm akışların toplam kütlesi sıfır veya negatif ({total_mass} ton). "
            "Kütle değerlerini kontrol edin."
        )

    actual_ratio = actual_mass / total_mass

    # %80 eşiği: AB yönetmeliğine göre 0.80
    ESIK = 0.80

    if actual_ratio >= ESIK:
        # Kural sağlanıyor: sonuç raporlanabilir
        report_status = "REPORTABLE"
        gap_register_notes = ""
    else:
        # KURAL SAĞLANMIYOR: Gap Register devreye girer
        report_status = "NOT_REPORTABLE"
        eksik_oran = (1.0 - actual_ratio) * 100

        gap_register_notes = (
            f"GAP REGISTER — VERİ KALİTESİ UYARIISI: "
            f"Öncül maddelerin yalnızca %{actual_ratio * 100:.1f}'i gerçek ölçüm "
            f"verisiyle desteklenmiştir (gerekli eşik: %80). "
            f"Toplam kütlenin %{eksik_oran:.1f}'ine karşılık gelen "
            f"{total_mass - actual_mass:.2f} ton veri için varsayılan/default "
            f"değerler kullanılmıştır. "
            f"Bu hesaplama AB CBAM Yönetmeliği çerçevesinde RAPORLANAMAZ. "
            f"Eksik kaynaklar için tedarikçi belgesi veya akredite ölçüm sonucu "
            f"temin edilmelidir."
        )

    return actual_ratio, report_status, gap_register_notes


# ─────────────────────────────────────────────────────────────────
# ANA HESAPLAMA MOTORU: TÜM DENKLEMLERİ BİR ARADA ÇALIŞTIRIR
# ─────────────────────────────────────────────────────────────────

def run_full_cbam_calculation(
    fuel_quantity: float,
    net_calorific_value: float,
    emission_factor: float,
    net_mass_produced_ton: float,
    precursor_flows: List[PrecursorFlow],
    oxidation_factor: float = 1.0
) -> CBAMCalculationResult:
    """
    Tüm CBAM hesaplama adımlarını sırasıyla çalıştırır ve
    tek bir CBAMCalculationResult nesnesi döner.

    Sıra:
      1. Denklem 6  → AD_i (enerji tüketimi)
      2. Denklem 5/7 → Em_i (doğrudan yanma emisyonu)
      3. Tedarikçi emisyon toplamı
      4. Denklem 48 → SEE (gömülü emisyon yoğunluğu)
      5. %80 Kuralı → Raporlanabilirlik denetimi

    Args:
        fuel_quantity (float):          FQ_i - Yakıt miktarı
        net_calorific_value (float):    NCV_i - Alt ısıl değer
        emission_factor (float):        EF_i - Emisyon faktörü
        net_mass_produced_ton (float):  AL_g - Üretilen net ürün kütlesi
        precursor_flows (list):         Öncül madde akışları listesi
        oxidation_factor (float):       OF_i - Oksidasyon faktörü (varsayılan 1.0)

    Returns:
        CBAMCalculationResult: Tüm hesaplama çıktıları

    Raises:
        ValueError, ZeroDivisionError: Alt fonksiyonlardan yükseltilir;
                                        service katmanında try-except ile yakalanır.
    """
    # Adım 1: Enerji tüketimi (Denklem 6)
    activity_data = calculate_activity_data(fuel_quantity, net_calorific_value)

    # Adım 2: Doğrudan yanma emisyonu (Denklem 5 & 7)
    direct_emission = calculate_direct_emission(activity_data, emission_factor, oxidation_factor)

    # Adım 3: Tedarikçi emisyon toplamı
    total_supplier_em = calculate_total_supplier_emission(precursor_flows)

    # Adım 4: Karmaşık Mal SEE hesabı (Denklem 48) — sıfır koruma içinde
    see = calculate_see(direct_emission, total_supplier_em, net_mass_produced_ton)

    # Adım 5: %80/20 Hakem kontrolü
    actual_ratio, report_status, gap_notes = check_eighty_percent_rule(precursor_flows)

    return CBAMCalculationResult(
        activity_data_mj=round(activity_data, 4),
        direct_emission_tco2e=round(direct_emission, 6),
        total_supplier_emission_tco2e=round(total_supplier_em, 6),
        see_tco2e_per_ton=round(see, 6),
        actual_data_ratio=round(actual_ratio, 4),
        report_status=report_status,
        gap_register_notes=gap_notes
    )
