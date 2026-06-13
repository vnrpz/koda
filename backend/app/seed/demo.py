"""Демо-наповнення: користувач, організація, довідники й приклад операцій.

Викликається під час старту, якщо БД порожня (``KODA_SEED_ON_STARTUP``).
Логін за замовчуванням: admin@koda.ua / admin
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from ..models import (
    BankAccount,
    CashRegister,
    Company,
    Counterparty,
    CounterpartyType,
    Document,
    DocumentLine,
    DocumentType,
    Nomenclature,
    NomenclatureType,
    Unit,
    User,
    VatRate,
    Warehouse,
)
from ..security import hash_password
from ..services import posting
from .chart_of_accounts import seed_chart


def seed_all(db: Session) -> None:
    seed_chart(db)

    if db.query(User).first():
        return  # вже наповнено

    db.add(User(
        email="admin@koda.ua",
        full_name="Адміністратор",
        role="admin",
        hashed_password=hash_password("admin"),
    ))

    company = Company(
        name='ТОВ "Демо Компанія"',
        edrpou="12345678",
        ipn="123456789012",
        is_vat_payer=True,
        tax_system="general",
        address="м. Київ, вул. Хрещатик, 1",
        director="Іваненко І.І.",
        accountant="Петренко П.П.",
    )
    db.add(company)
    db.flush()

    bank = BankAccount(company_id=company.id, name="Основний рахунок",
                       iban="UA123456789012345678901234567", bank_name="ПриватБанк",
                       account_code="311")
    cash = CashRegister(company_id=company.id, name="Головна каса", account_code="301")
    db.add_all([bank, cash])

    pcs = Unit(code="2009", name="шт")
    hour = Unit(code="2010", name="год")
    db.add_all([pcs, hour])
    db.flush()

    buyer = Counterparty(name='ТОВ "Покупець"', type=CounterpartyType.LEGAL,
                         edrpou="87654321", is_vat_payer=True,
                         address="м. Львів, вул. Свободи, 5")
    supplier = Counterparty(name='ТОВ "Постачальник"', type=CounterpartyType.LEGAL,
                            edrpou="11223344", is_vat_payer=True)
    db.add_all([buyer, supplier])

    wh = Warehouse(name="Основний склад")
    db.add(wh)
    db.flush()

    laptop = Nomenclature(name="Ноутбук", sku="NB-001", type=NomenclatureType.GOODS,
                          unit_id=pcs.id, vat_rate=VatRate.VAT20,
                          price=Decimal("30000"), cost=Decimal("22000"), uktzed="8471300000")
    consulting = Nomenclature(name="Консультаційні послуги", type=NomenclatureType.SERVICE,
                              unit_id=hour.id, vat_rate=VatRate.VAT20, price=Decimal("1200"))
    db.add_all([laptop, consulting])
    db.flush()

    # Приклад: придбання товару, реалізація, оплата.
    purchase = Document(type=DocumentType.PURCHASE, number="ПН-1", date=date(2026, 1, 10),
                        company_id=company.id, counterparty_id=supplier.id,
                        warehouse_id=wh.id, currency="UAH")
    purchase.lines.append(DocumentLine(nomenclature_id=laptop.id, quantity=Decimal("5"),
                                       price=Decimal("26400"), vat_rate=VatRate.VAT20))
    db.add(purchase)
    db.flush()
    posting.post_document(db, purchase)

    sale = Document(type=DocumentType.SALES_DELIVERY, number="ВН-1", date=date(2026, 1, 15),
                    company_id=company.id, counterparty_id=buyer.id,
                    warehouse_id=wh.id, currency="UAH")
    sale.lines.append(DocumentLine(nomenclature_id=laptop.id, quantity=Decimal("2"),
                                   price=Decimal("30000"), vat_rate=VatRate.VAT20))
    db.add(sale)
    db.flush()
    posting.post_document(db, sale)

    pay = Document(type=DocumentType.BANK_IN, number="Б-1", date=date(2026, 1, 20),
                   company_id=company.id, counterparty_id=buyer.id,
                   bank_account_id=bank.id, amount=Decimal("60000"), currency="UAH")
    db.add(pay)
    db.flush()
    posting.post_document(db, pay)

    db.commit()
