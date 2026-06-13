"""Доменні моделі KODA.

Облікове ядро побудоване навколо:
  * Account        — рахунок Плану рахунків;
  * Document       — первинний документ (накладна, акт, ордер тощо);
  * JournalEntry   — бухгалтерська проводка (Дт/Кт), породжена документом.

Документи самі по собі НЕ впливають на баланс — вони лише формують проводки
через сервіс ``services.posting``. Звіти читають виключно журнал проводок.
Це гарантує цілісність обліку незалежно від кількості типів документів.
"""
from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

MONEY = Numeric(18, 2)
QTY = Numeric(18, 3)


# --------------------------------------------------------------------------- #
# Перелічення
# --------------------------------------------------------------------------- #
class AccountKind(str, enum.Enum):
    """Тип рахунку за характером сальдо."""

    ACTIVE = "active"          # активний (сальдо за дебетом)
    PASSIVE = "passive"        # пасивний (сальдо за кредитом)
    ACTIVE_PASSIVE = "active_passive"  # активно-пасивний


class CounterpartyType(str, enum.Enum):
    LEGAL = "legal"            # юридична особа
    INDIVIDUAL = "individual"  # фізична особа / ФОП


class VatRate(str, enum.Enum):
    """Ставки ПДВ, чинні в Україні."""

    VAT20 = "vat20"      # 20%
    VAT14 = "vat14"      # 14% (окремі с/г товари)
    VAT7 = "vat7"        # 7% (ліки, медвироби тощо)
    VAT0 = "vat0"        # 0% (експорт)
    NONE = "none"        # без ПДВ / не об'єкт

    @property
    def percent(self) -> Decimal:
        return {
            VatRate.VAT20: Decimal("20"),
            VatRate.VAT14: Decimal("14"),
            VatRate.VAT7: Decimal("7"),
            VatRate.VAT0: Decimal("0"),
            VatRate.NONE: Decimal("0"),
        }[self]


class NomenclatureType(str, enum.Enum):
    GOODS = "goods"      # товар
    SERVICE = "service"  # послуга


class DocumentType(str, enum.Enum):
    INVOICE = "invoice"                 # рахунок на оплату
    SALES_DELIVERY = "sales_delivery"   # видаткова накладна (реалізація товарів)
    SERVICE_ACT = "service_act"         # акт виконаних робіт (реалізація послуг)
    PURCHASE = "purchase"               # прибуткова накладна (придбання)
    BANK_IN = "bank_in"                 # надходження на рахунок
    BANK_OUT = "bank_out"               # списання з рахунку
    CASH_IN = "cash_in"                 # прибутковий касовий ордер (ПКО)
    CASH_OUT = "cash_out"               # видатковий касовий ордер (ВКО)
    TAX_INVOICE = "tax_invoice"         # податкова накладна


# --------------------------------------------------------------------------- #
# Автентифікація / користувачі
# --------------------------------------------------------------------------- #
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(50), default="accountant")  # admin / accountant / viewer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# --------------------------------------------------------------------------- #
# Організація (юрособа/ФОП), за якою ведеться облік
# --------------------------------------------------------------------------- #
class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    edrpou: Mapped[str] = mapped_column(String(12), default="")   # ЄДРПОУ (юр) / РНОКПП (ФОП)
    ipn: Mapped[str] = mapped_column(String(12), default="")       # ІПН платника ПДВ
    is_vat_payer: Mapped[bool] = mapped_column(Boolean, default=True)
    tax_system: Mapped[str] = mapped_column(String(50), default="general")  # general / single_tax
    address: Mapped[str] = mapped_column(String(500), default="")
    director: Mapped[str] = mapped_column(String(255), default="")
    accountant: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# --------------------------------------------------------------------------- #
# План рахунків
# --------------------------------------------------------------------------- #
class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("code", name="uq_account_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), index=True)   # напр. "311", "361"
    name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[AccountKind] = mapped_column(Enum(AccountKind), default=AccountKind.ACTIVE)
    parent_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_group: Mapped[bool] = mapped_column(Boolean, default=False)   # синтетичний рахунок-група
    off_balance: Mapped[bool] = mapped_column(Boolean, default=False)  # забалансовий
    currency: Mapped[bool] = mapped_column(Boolean, default=False)     # валютний облік
    quantitative: Mapped[bool] = mapped_column(Boolean, default=False)  # кількісний облік


# --------------------------------------------------------------------------- #
# Довідники
# --------------------------------------------------------------------------- #
class Counterparty(Base):
    __tablename__ = "counterparties"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    type: Mapped[CounterpartyType] = mapped_column(Enum(CounterpartyType), default=CounterpartyType.LEGAL)
    edrpou: Mapped[str] = mapped_column(String(12), default="")
    ipn: Mapped[str] = mapped_column(String(12), default="")
    is_vat_payer: Mapped[bool] = mapped_column(Boolean, default=False)
    address: Mapped[str] = mapped_column(String(500), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    bank_account: Mapped[str] = mapped_column(String(34), default="")  # IBAN
    notes: Mapped[str] = mapped_column(Text, default="")


class Unit(Base):
    __tablename__ = "units"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), default="")   # код ДКПП/КСПОВО
    name: Mapped[str] = mapped_column(String(50))               # напр. "шт", "кг", "год"


class Nomenclature(Base):
    __tablename__ = "nomenclature"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    sku: Mapped[str] = mapped_column(String(50), default="")
    type: Mapped[NomenclatureType] = mapped_column(Enum(NomenclatureType), default=NomenclatureType.GOODS)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("units.id"), nullable=True)
    vat_rate: Mapped[VatRate] = mapped_column(Enum(VatRate), default=VatRate.VAT20)
    price: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))   # ціна продажу з ПДВ
    cost: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))    # облікова собівартість
    uktzed: Mapped[str] = mapped_column(String(15), default="")           # код УКТ ЗЕД (для ПН)

    unit: Mapped[Unit | None] = relationship()


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))


class BankAccount(Base):
    __tablename__ = "bank_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(255))
    iban: Mapped[str] = mapped_column(String(34), default="")
    bank_name: Mapped[str] = mapped_column(String(255), default="")
    currency: Mapped[str] = mapped_column(String(3), default="UAH")
    account_code: Mapped[str] = mapped_column(String(10), default="311")  # рахунок обліку


class CashRegister(Base):
    __tablename__ = "cash_registers"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(255))
    currency: Mapped[str] = mapped_column(String(3), default="UAH")
    account_code: Mapped[str] = mapped_column(String(10), default="301")


class Contract(Base):
    __tablename__ = "contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    counterparty_id: Mapped[int] = mapped_column(ForeignKey("counterparties.id"))
    number: Mapped[str] = mapped_column(String(50))
    date: Mapped[date] = mapped_column(Date, default=date.today)
    name: Mapped[str] = mapped_column(String(255), default="")

    counterparty: Mapped[Counterparty] = relationship()


# --------------------------------------------------------------------------- #
# Документи та їх рядки
# --------------------------------------------------------------------------- #
class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[DocumentType] = mapped_column(Enum(DocumentType), index=True)
    number: Mapped[str] = mapped_column(String(50), default="")
    date: Mapped[date] = mapped_column(Date, default=date.today, index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey("counterparties.id"), nullable=True)
    contract_id: Mapped[int | None] = mapped_column(ForeignKey("contracts.id"), nullable=True)
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    bank_account_id: Mapped[int | None] = mapped_column(ForeignKey("bank_accounts.id"), nullable=True)
    cash_register_id: Mapped[int | None] = mapped_column(ForeignKey("cash_registers.id"), nullable=True)

    # Сума документа (з ПДВ) — для платіжних/безтоварних документів задається прямо.
    amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    vat_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(3), default="UAH")
    comment: Mapped[str] = mapped_column(Text, default="")
    posted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)  # проведено
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    company: Mapped[Company] = relationship()
    counterparty: Mapped[Counterparty | None] = relationship()
    lines: Mapped[list[DocumentLine]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    entries: Mapped[list[JournalEntry]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentLine(Base):
    __tablename__ = "document_lines"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"))
    nomenclature_id: Mapped[int | None] = mapped_column(ForeignKey("nomenclature.id"), nullable=True)
    description: Mapped[str] = mapped_column(String(500), default="")
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal("1"))
    price: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))   # ціна з ПДВ
    vat_rate: Mapped[VatRate] = mapped_column(Enum(VatRate), default=VatRate.VAT20)
    # amount — сума рядка з ПДВ (quantity * price), зберігається для зручності звітів.
    amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    vat_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))

    document: Mapped[Document] = relationship(back_populates="lines")
    nomenclature: Mapped[Nomenclature | None] = relationship()


# --------------------------------------------------------------------------- #
# Бухгалтерська проводка
# --------------------------------------------------------------------------- #
class JournalEntry(Base):
    """Один запис подвійного запису: Дт debit_code / Кт credit_code на amount."""

    __tablename__ = "journal_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    debit_code: Mapped[str] = mapped_column(String(10), index=True)
    credit_code: Mapped[str] = mapped_column(String(10), index=True)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    quantity: Mapped[Decimal] = mapped_column(QTY, default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(3), default="UAH")
    # Аналітика
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey("counterparties.id"), nullable=True)
    nomenclature_id: Mapped[int | None] = mapped_column(ForeignKey("nomenclature.id"), nullable=True)
    content: Mapped[str] = mapped_column(String(500), default="")  # зміст проводки

    document: Mapped[Document] = relationship(back_populates="entries")
    counterparty: Mapped[Counterparty | None] = relationship()
