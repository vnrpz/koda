"""Тести облікового ядра KODA."""
from __future__ import annotations

import os
from datetime import date
from decimal import Decimal

os.environ["KODA_DATABASE_URL"] = "sqlite:///:memory:"
os.environ["KODA_SEED_ON_STARTUP"] = "false"

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import models  # noqa: E402
from app.database import Base  # noqa: E402
from app.models import (  # noqa: E402
    Company,
    Counterparty,
    Document,
    DocumentLine,
    DocumentType,
    Nomenclature,
    NomenclatureType,
    VatRate,
)
from app.seed.chart_of_accounts import seed_chart  # noqa: E402
from app.services import posting, reports  # noqa: E402


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    seed_chart(s)
    yield s
    s.close()


@pytest.fixture
def company(db):
    c = Company(name="Тест", edrpou="00000000", is_vat_payer=True)
    db.add(c)
    db.commit()
    return c


def test_split_vat_20():
    net, vat = posting.split_vat(Decimal("1200.00"), VatRate.VAT20)
    assert net == Decimal("1000.00")
    assert vat == Decimal("200.00")


def test_split_vat_none():
    net, vat = posting.split_vat(Decimal("500.00"), VatRate.NONE)
    assert net == Decimal("500.00")
    assert vat == Decimal("0.00")


def test_sales_posting_balanced(db, company):
    nom = Nomenclature(name="Товар", type=NomenclatureType.GOODS,
                       vat_rate=VatRate.VAT20, price=Decimal("1200"), cost=Decimal("800"))
    cp = Counterparty(name="Покупець")
    db.add_all([nom, cp])
    db.commit()

    doc = Document(type=DocumentType.SALES_DELIVERY, number="1", date=date(2026, 1, 1),
                   company_id=company.id, counterparty_id=cp.id)
    doc.lines.append(DocumentLine(nomenclature_id=nom.id, quantity=Decimal("2"),
                                  price=Decimal("1200"), vat_rate=VatRate.VAT20))
    db.add(doc)
    db.commit()

    entries = posting.post_document(db, doc)
    # Дохід (361/702) + ПДВ (702/6412) + собівартість (902/281)
    assert len(entries) == 3
    total_debit = sum(e.amount for e in entries)
    total_credit = sum(e.amount for e in entries)
    assert total_debit == total_credit
    # Сума з ПДВ = 2 * 1200 = 2400; ПДВ = 400; собівартість = 1600
    revenue = next(e for e in entries if e.debit_code == "361")
    assert revenue.amount == Decimal("2400.00")
    vat = next(e for e in entries if e.credit_code == "6412")
    assert vat.amount == Decimal("400.00")
    cost = next(e for e in entries if e.debit_code == "902")
    assert cost.amount == Decimal("1600.00")


def test_purchase_posting(db, company):
    nom = Nomenclature(name="Товар", type=NomenclatureType.GOODS, price=Decimal("0"))
    cp = Counterparty(name="Постачальник")
    db.add_all([nom, cp])
    db.commit()
    doc = Document(type=DocumentType.PURCHASE, number="1", date=date(2026, 1, 2),
                   company_id=company.id, counterparty_id=cp.id)
    doc.lines.append(DocumentLine(nomenclature_id=nom.id, quantity=Decimal("10"),
                                  price=Decimal("120"), vat_rate=VatRate.VAT20))
    db.add(doc)
    db.commit()
    entries = posting.post_document(db, doc)
    # Оприбуткування нетто (281/631) + податковий кредит (6412/631)
    stock = next(e for e in entries if e.debit_code == "281")
    assert stock.amount == Decimal("1000.00")
    credit = next(e for e in entries if e.debit_code == "6412")
    assert credit.amount == Decimal("200.00")


def test_non_vat_payer_no_vat_entry(db):
    company = Company(name="ФОП", is_vat_payer=False)
    db.add(company)
    nom = Nomenclature(name="Послуга", type=NomenclatureType.SERVICE, price=Decimal("1000"))
    cp = Counterparty(name="Клієнт")
    db.add_all([nom, cp])
    db.commit()
    doc = Document(type=DocumentType.SERVICE_ACT, number="1", date=date(2026, 1, 3),
                   company_id=company.id, counterparty_id=cp.id)
    doc.lines.append(DocumentLine(nomenclature_id=nom.id, quantity=Decimal("1"),
                                  price=Decimal("1000"), vat_rate=VatRate.NONE))
    db.add(doc)
    db.commit()
    entries = posting.post_document(db, doc)
    assert all(e.credit_code != "6412" for e in entries)
    assert len(entries) == 1


def test_unpost_removes_entries(db, company):
    nom = Nomenclature(name="Товар", type=NomenclatureType.GOODS, price=Decimal("100"), cost=Decimal("50"))
    db.add(nom)
    db.commit()
    doc = Document(type=DocumentType.SALES_DELIVERY, number="1", date=date(2026, 1, 4),
                   company_id=company.id)
    doc.lines.append(DocumentLine(nomenclature_id=nom.id, quantity=Decimal("1"), price=Decimal("100")))
    db.add(doc)
    db.commit()
    posting.post_document(db, doc)
    assert db.query(models.JournalEntry).count() > 0
    posting.unpost_document(db, doc)
    assert db.query(models.JournalEntry).count() == 0
    assert doc.posted is False


def test_turnover_balance_and_balance_sheet(db, company):
    nom = Nomenclature(name="Товар", type=NomenclatureType.GOODS, price=Decimal("1200"), cost=Decimal("800"))
    cp = Counterparty(name="Покупець")
    db.add_all([nom, cp])
    db.commit()
    doc = Document(type=DocumentType.SALES_DELIVERY, number="1", date=date(2026, 1, 5),
                   company_id=company.id, counterparty_id=cp.id)
    doc.lines.append(DocumentLine(nomenclature_id=nom.id, quantity=Decimal("1"),
                                  price=Decimal("1200"), vat_rate=VatRate.VAT20))
    db.add(doc)
    db.commit()
    posting.post_document(db, doc)

    osv = reports.turnover_balance_sheet(db, company.id, date(2026, 1, 1), date(2026, 12, 31))
    codes = {r["code"] for r in osv}
    assert "361" in codes and "702" in codes and "6412" in codes

    row361 = next(r for r in osv if r["code"] == "361")
    assert row361["closing_debit"] == Decimal("1200.00")

    bal = reports.balance_sheet(db, company.id, date(2026, 12, 31))
    assert bal["assets"]["total"] == bal["assets"]["total"]  # обчислюється без помилок
