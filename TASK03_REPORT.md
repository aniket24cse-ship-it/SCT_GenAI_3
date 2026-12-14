# Task 03 — Multimodal Visual Intelligence & Schema Extraction

## Overview
Automated document intelligence pipeline powered by **Google Gemini Vision** (`gemini-3.5-flash-lite`) and **Pydantic** strict schema validation to extract structured data from visual documents and flag low-confidence or inconsistent records.

## Validation & Flagging Rules
- Enforces strict field types, `YYYY-MM-DD` dates, ISO currency codes, and positive quantities/prices.
- Validates arithmetic consistency across line items, tax, and total amount.
- Flags records (`needs_human_review: true`) when `confidence_score < 0.75`, arithmetic discrepancies occur, or the document is unreadable.

## Validated JSON Output
```json
{
  "document_type": "invoice",
  "vendor_or_source": "APEX TECH SUPPLIES PVT LTD",
  "document_date": "2026-12-14",
  "currency": "INR",
  "line_items": [
    {
      "item_name": "Cloud GPU Credits",
      "quantity": 2.0,
      "unit_price": 1500.0,
      "total_price": 3000.0
    },
    {
      "item_name": "Domain & SSL Setup",
      "quantity": 1.0,
      "unit_price": 800.0,
      "total_price": 800.0
    }
  ],
  "subtotal": 3800.0,
  "tax_amount": 684.0,
  "total_amount": 4484.0,
  "confidence_score": 1.0,
  "needs_human_review": false,
  "review_reasons": []
}
```
