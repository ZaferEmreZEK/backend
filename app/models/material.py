"""
Bu dosya, CBAM sistemindeki hammadde ve ürün (mal) tablolarını tanımlar.
'Material' hem öncül madde (precursor) hem de karmaşık mal (complex good)
için kullanılır; 'material_type' alanı ikisini ayırt eder.

OSTİM MVP Senaryosu:
  - Öncül Madde: Tedarikçiden alınan Ham Çelik Kütük
  - Karmaşık Mal: Fırında işlenerek üretilen Çelik Vida
"""

from sqlalchemy import Column, Integer, String, Float, Boolean, Enum as SAEnum, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from app.database import Base


class MaterialType(str, enum.Enum):
    """
    Malzeme tipini belirleyen enum.
    PRECURSOR  → Öncül madde: tedarikçiden gelen girdi (ör: Ham Çelik Kütük)
    PRODUCT    → Karmaşık mal: tesisin ürettiği çıktı  (ör: Çelik Vida)
    """
    PRECURSOR = "PRECURSOR"
    PRODUCT = "PRODUCT"


class Material(Base):
    """
    'materials' tablosu: Hem giriş hammaddelerini hem de çıkış ürünlerini tutar.
    Her material kaydı bir MaterialFlow içinde referans olarak kullanılır.
    """
    __tablename__ = "materials"

    # --- Birincil Anahtar ---
    id = Column(Integer, primary_key=True, index=True)

    # --- Tanımlayıcı Bilgiler ---
    # Malzemenin adı (ör: "Ham Çelik Kütük 8mm", "M6 Çelik Vida")
    name = Column(String(255), nullable=False)

    # CN (Combined Nomenclature) kodu: CBAM kapsamındaki gümrük tarife kodu
    # Örnek: 7207 = Yarı mamul çelik ürünler
    cn_code = Column(String(20), nullable=True)

    # Malzeme tipi: öncül madde mi, karmaşık mal mı?
    material_type = Column(SAEnum(MaterialType), nullable=False)

    # Ölçü birimi: ton, kg, adet gibi (genellikle CBAM için 'ton')
    unit = Column(String(20), default="ton", nullable=False)

    # --- İlişkiler ---
    # Bu malzemenin dahil olduğu akışlar (MaterialFlow)
    flows = relationship("MaterialFlow", back_populates="material")

    # --- Zaman Damgaları ---
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Material id={self.id} name='{self.name}' type={self.material_type}>"
