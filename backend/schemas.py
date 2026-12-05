from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class InvoiceInput(BaseModel):
    invoice_number: str = Field(min_length=1, max_length=128)
    seller: str = Field(min_length=1, max_length=256)
    buyer: str = Field(min_length=1, max_length=256)
    amount: Decimal = Field(gt=0, le=Decimal("999999999999.99"))
    currency: str = Field(min_length=3, max_length=3)
    issue_date: date

    @field_validator("invoice_number", "seller", "buyer")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if not value.isalpha():
            raise ValueError("currency must be a three-letter ISO code")
        return value

    def as_payload(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "seller": self.seller,
            "buyer": self.buyer,
            "amount": f"{self.amount:.2f}",
            "currency": self.currency,
            "issue_date": self.issue_date.isoformat(),
        }


class ApplicationCreate(BaseModel):
    invoice_number: str
    seller: str
    buyer: str
    amount: Decimal
    currency: str
    issue_date: date

    def to_invoice(self) -> InvoiceInput:
        return InvoiceInput.model_validate(self.model_dump())


class DecisionInput(BaseModel):
    action: Literal["release", "stop"]
    reason: str = Field(min_length=5, max_length=2000)


class EvaluateRequest(BaseModel):
    rerun_llm: bool = False
