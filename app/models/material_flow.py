"""
Bu dosya, CBAM sistemindeki malzeme akışı tablosunu tanımlar.
'MaterialFlow' bir prosese giren her öncül madde kaydını tutar.

Neden bu tablo kritik?
  ─ %80/20 Kuralı burada denetlenir.
  ─ Her satırda "is_actual_data" bayrağı vardır:
      True  → KOBİ gerçek ölçümle temin etti (gerçek veri)
      False → Varsayılan/default değer kullanıldı (uydurma / tahmini)
  ─ Prosese giren tüm precursor'ların kütlesine göre
    gerçek veri yüzdesi hesaplanır.

Tedarikçi Emisyonu:
  ─ supplier_see_tco2e_per_ton: tedarikçinin kütüğe bildirdiği SEE.
  ─ Bu değer de is_actual_data'ya tabidir; yoksa AB varsayılan değeri kullanılır.
"""

from sqlalchemy import Column, Integer, Float, Boolean, ForeignKey, String, DateTime, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class MaterialFlow(Base):
    """
    'material_flows' tablosu: Bir prosese giren her hammadde (precursor) akışını tanımlar.
    Process ve Material tablolarına Foreign Key ile bağlıdır.
    """
    __tablename__ = "material_flows"

    # --- Birincil Anahtar ---
    id = Column(Integer, primary_key=True, index=True)

    # --- Foreign Key: Hangi prosese ait? ---
    process_id = Column(Integer, ForeignKey("processes.id"), nullable=False, index=True)

    # --- Foreign Key: Hangi malzeme? ---
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False)

    # --- Miktar Bilgisi ---
    # Bu akışta kaç ton öncül madde kullanıldı?
    quantity_ton = Column(Float, nullable=False, comment="Kullanılan öncül madde miktarı (ton)")

    # --- VERİ KALİTESİ BAYRAGI (%80 Kuralının Kalbi) ---
    # True  = Gerçek ölçüm / tedarikçi belgesi / lab raporu ile doğrulandı
    # False = Varsayılan (AB default) değer kullanıldı; eksik/tahmini
    is_actual_data = Column(
        Boolean,
        default=False,
        nullable=False,
        comment="True=Gerçek veri, False=Varsayılan/Default veri (%80 kuralı için kritik)"
    )

    # --- Tedarikçi Emisyon Değeri ---
    # Tedarikçinin bildirdiği hammadde için Spesifik Gömülü Emisyon (tCO2e/ton)
    # is_actual_data=False ise bu değer AB resmi default tablosundan gelir.
    supplier_see_tco2e_per_ton = Column(
        Float,
        nullable=True,
        comment="Tedarikçiden gelen SEE değeri (tCO2e/ton); yoksa AB default kullanılır"
    )

    # --- Veri Kaynağı Açıklaması ---
    # Audit için: "Tedarikçi faturası", "AB Default Tablo 2", "Lab Raporu #42" gibi
    data_source_description = Column(Text, nullable=True)

    # --- Toplam Tedarikçi Emisyonu (Hesaplanan) ---
    # = quantity_ton * supplier_see_tco2e_per_ton
    # cbam_service tarafından doldurulur
    total_supplier_emission_tco2e = Column(Float, nullable=True)

    # --- Zaman Damgaları ---
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # --- İlişkiler ---
    # Hangi prosese ait olduğu (Process.material_flows ile çift yönlü)
    process = relationship("Process", back_populates="material_flows")

    # Hangi malzemeye referans ediyor
    material = relationship("Material", back_populates="flows")

    def __repr__(self):
        return (
            f"<MaterialFlow id={self.id} process_id={self.process_id} "
            f"qty={self.quantity_ton}ton actual={self.is_actual_data}>"
        )
