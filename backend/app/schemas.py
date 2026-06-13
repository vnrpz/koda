"""Pydantic-схеми для API KODA."""
from __future__ import annotations

from datetime import date as DateType
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from .models import (
    AccountKind,
    CounterpartyType,
    DocumentType,
    NomenclatureType,
    VatRate,
)


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Авторизація ---
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: str
    password: str
    full_name: str = ""
    role: str = "accountant"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool


# --- Компанія ---
class CompanyIn(BaseModel):
    name: str
    edrpou: str = ""
    ipn: str = ""
    is_vat_payer: bool = True
    tax_system: str = "general"
    address: str = ""
    director: str = ""
    accountant: str = ""


class CompanyOut(ORM):
    id: int
    name: str
    edrpou: str
    ipn: str
    is_vat_payer: bool
    tax_system: str
    address: str
    director: str
    accountant: str


# --- Рахунок плану рахунків ---
class AccountOut(ORM):
    id: int
    code: str
    name: str
    kind: AccountKind
    parent_code: str | None
    is_group: bool
    off_balance: bool


# --- Контрагент ---
class CounterpartyIn(BaseModel):
    name: str
    type: CounterpartyType = CounterpartyType.LEGAL
    edrpou: str = ""
    ipn: str = ""
    is_vat_payer: bool = False
    address: str = ""
    phone: str = ""
    email: str = ""
    bank_account: str = ""
    notes: str = ""


class CounterpartyOut(ORM):
    id: int
    name: str
    type: CounterpartyType
    edrpou: str
    ipn: str
    is_vat_payer: bool
    address: str
    phone: str
    email: str
    bank_account: str


# --- Номенклатура ---
class NomenclatureIn(BaseModel):
    name: str
    sku: str = ""
    type: NomenclatureType = NomenclatureType.GOODS
    unit_id: int | None = None
    vat_rate: VatRate = VatRate.VAT20
    price: Decimal = Decimal("0")
    cost: Decimal = Decimal("0")
    uktzed: str = ""


class NomenclatureOut(ORM):
    id: int
    name: str
    sku: str
    type: NomenclatureType
    unit_id: int | None
    vat_rate: VatRate
    price: Decimal
    cost: Decimal
    uktzed: str


# --- Документи ---
class DocumentLineIn(BaseModel):
    nomenclature_id: int | None = None
    description: str = ""
    quantity: Decimal = Decimal("1")
    price: Decimal = Decimal("0")
    vat_rate: VatRate = VatRate.VAT20


class DocumentLineOut(ORM):
    id: int
    nomenclature_id: int | None
    description: str
    quantity: Decimal
    price: Decimal
    vat_rate: VatRate
    amount: Decimal
    vat_amount: Decimal


class DocumentIn(BaseModel):
    type: DocumentType
    number: str = ""
    date: DateType = Field(default_factory=DateType.today)
    company_id: int
    counterparty_id: int | None = None
    contract_id: int | None = None
    warehouse_id: int | None = None
    bank_account_id: int | None = None
    cash_register_id: int | None = None
    amount: Decimal = Decimal("0")
    currency: str = "UAH"
    comment: str = ""
    lines: list[DocumentLineIn] = []


class JournalEntryOut(ORM):
    id: int
    date: DateType
    debit_code: str
    credit_code: str
    amount: Decimal
    content: str


class DocumentOut(ORM):
    id: int
    type: DocumentType
    number: str
    date: DateType
    company_id: int
    counterparty_id: int | None
    amount: Decimal
    vat_amount: Decimal
    currency: str
    comment: str
    posted: bool
    lines: list[DocumentLineOut] = []
    entries: list[JournalEntryOut] = []
