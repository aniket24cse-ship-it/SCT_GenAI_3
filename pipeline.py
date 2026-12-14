import json
import os
from datetime import date
from typing import List, Literal, Optional
from google import genai
from google.genai import types
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field, field_validator, model_validator

# 1. Gemini API Key set (replace with your own key when running)
os.environ["GEMINI_API_KEY"] = "YOUR_GEMINI_API_KEY"


# 2. Strict Pydantic Schema + Validation & Flagging Logic
class LineItem(BaseModel):
    item_name: str = Field(..., min_length=1)
    quantity: float = Field(..., ge=0)
    unit_price: float = Field(..., ge=0)
    total_price: float = Field(..., ge=0)

    @model_validator(mode="after")
    def verify_line_total(self) -> "LineItem":
        if self.quantity <= 0:
            raise ValueError(f"Quantity must be greater than 0 for '{self.item_name}'")
        expected = round(self.quantity * self.unit_price, 2)
        if abs(expected - round(self.total_price, 2)) > 0.05:
            raise ValueError(
                f"Line total mismatch for '{self.item_name}': got {self.total_price}, expected ~{expected}"
            )
        return self


class DocumentExtractionResult(BaseModel):
    document_type: Literal["invoice", "receipt", "handwritten_note", "diagram", "other_or_unreadable"]
    vendor_or_source: Optional[str] = None
    document_date: Optional[date] = None
    currency: Optional[str] = None
    line_items: List[LineItem] = Field(default_factory=list)
    subtotal: Optional[float] = Field(default=None, ge=0)
    tax_amount: Optional[float] = Field(default=None, ge=0)
    total_amount: Optional[float] = Field(default=None, ge=0)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    needs_human_review: bool = Field(default=False)
    review_reasons: List[str] = Field(default_factory=list)

    @field_validator("currency")
    @classmethod
    def clean_currency(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v_clean = v.strip().upper()
        currency_map = {
            "₹": "INR", "RS": "INR", "RS.": "INR", "INR": "INR",
            "$": "USD", "USD": "USD", "€": "EUR", "EUR": "EUR"
        }
        if v_clean in currency_map:
            return currency_map[v_clean]
        if len(v_clean) == 3 and v_clean.isalpha():
            return v_clean
        raise ValueError(f"Unsupported currency code: '{v}'")

    @model_validator(mode="after")
    def validate_and_flag(self) -> "DocumentExtractionResult":
        reasons = list(self.review_reasons)

        if self.document_type == "other_or_unreadable":
            reasons.append("Document classified as unreadable or unsupported.")

        if self.confidence_score < 0.75:
            reasons.append(f"Low confidence score ({self.confidence_score:.2f} < 0.75).")

        if self.line_items and self.total_amount is not None:
            items_sum = round(sum(item.total_price for item in self.line_items), 2)
            tax = self.tax_amount or 0.0
            expected_total = round(items_sum + tax, 2)
            if abs(expected_total - round(self.total_amount, 2)) > 0.10:
                reasons.append(
                    f"Total amount ({self.total_amount}) does not match items + tax ({expected_total})."
                )

        self.review_reasons = reasons
        self.needs_human_review = len(reasons) > 0
        return self


def create_sample_invoice(image_path: str = "sample_invoice.png") -> str:
    img = Image.new("RGB", (720, 420), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 30), "APEX TECH SUPPLIES PVT LTD", fill="black")
    draw.text((40, 90), "Date: 2026-12-14", fill="black")
    draw.text((40, 140), "1. Cloud GPU Credits (x2 @ 1500.00) = 3000.00 INR", fill="black")
    draw.text((40, 170), "2. Domain & SSL Setup (x1 @ 800.00)  = 800.00 INR", fill="black")
    draw.text((40, 220), "Subtotal: 3800.00 INR", fill="black")
    draw.text((40, 250), "GST (18%): 684.00 INR", fill="black")
    draw.text((40, 285), "Total Payable: 4484.00 INR", fill="black")
    img.save(image_path)
    return image_path


def extract_document(image_path: str = "sample_invoice.png") -> dict:
    if not os.path.exists(image_path):
        create_sample_invoice(image_path)

    client = genai.Client()
    prompt = (
        "Extract structured information from this document image. "
        "If the image is blurry, cut off, unreadable, or invalid, set document_type to "
        "'other_or_unreadable', set confidence_score below 0.5, and add a clear reason in review_reasons. "
        "Otherwise, extract vendor_or_source, document_date (YYYY-MM-DD), currency (3-letter code like INR/USD), "
        "line_items (item_name, quantity, unit_price, total_price), subtotal, tax_amount, total_amount, "
        "and an honest confidence_score between 0.0 and 1.0."
    )

    candidate_models = [
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-3-flash-preview",
    ]

    response = None
    used_model = None
    last_err = None

    for model_name in candidate_models:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=[Image.open(image_path), prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_json_schema=DocumentExtractionResult.model_json_schema(),
                    temperature=0.0,
                ),
            )
            used_model = model_name
            break
        except Exception as err:
            last_err = err

    if response is None:
        raise RuntimeError(f"All candidate models failed. Last error: {last_err}")

    validated_data = DocumentExtractionResult.model_validate_json(response.text)
    result = validated_data.model_dump(mode="json")
    result["model_used"] = used_model
    return result


if __name__ == "__main__":
    output_dict = extract_document()
    print(json.dumps(output_dict, indent=2))
