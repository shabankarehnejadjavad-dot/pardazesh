
from dataclasses import dataclass, field


@dataclass
class ProductData:

    supplier_id: str
    title: str

    variant_title: str
    purchase_price: int

    category: str = "other"

    marketing_text: str = ""
    original_caption: str = ""

    image_file_id: str = ""

    attributes: dict = field(
        default_factory=dict
    )

    profit: int = 0
    sale_price: int = 0
