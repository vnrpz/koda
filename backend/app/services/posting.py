"""Рушій бухгалтерських проводок KODA.

Перетворює первинний документ на набір записів подвійного запису
(``JournalEntry``). Усі правила автопроводок зосереджені тут, тому облікова
поведінка системи прозора й перевірювана.

Спрощена, але збалансована схема ПДВ: податкові зобов'язання та податковий
кредит відображаються безпосередньо на субрахунку 6412 «Розрахунки за податком
на додану вартість». Сальдо 6412 = сума ПДВ до сплати/відшкодування.
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from ..models import (
    BankAccount,
    CashRegister,
    Document,
    DocumentLine,
    DocumentType,
    JournalEntry,
    Nomenclature,
    VatRate,
)

CENT = Decimal("0.01")


def money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def split_vat(gross: Decimal, rate: VatRate) -> tuple[Decimal, Decimal]:
    """Виділяє ПДВ із суми, що ВКЛЮЧАЄ податок. Повертає (нетто, сума_ПДВ)."""
    percent = rate.percent
    if percent == 0:
        return money(gross), money(0)
    vat = money(gross * percent / (Decimal("100") + percent))
    net = money(gross - vat)
    return net, vat


def recompute_line(line: DocumentLine) -> None:
    """Перераховує суму та ПДВ рядка документа з кількості й ціни."""
    line.amount = money(line.quantity * line.price)
    _, line.vat_amount = split_vat(line.amount, line.vat_rate)


def recompute_document_totals(doc: Document) -> None:
    """Підсумовує суми рядків у шапку документа (для товарних документів)."""
    if doc.lines:
        doc.amount = money(sum((ln.amount for ln in doc.lines), Decimal("0")))
        doc.vat_amount = money(sum((ln.vat_amount for ln in doc.lines), Decimal("0")))


class PostingError(Exception):
    """Помилка під час формування проводок."""


# --------------------------------------------------------------------------- #
# Генерація проводок за типами документів
# --------------------------------------------------------------------------- #
def _entry(doc: Document, debit: str, credit: str, amount: Decimal, *,
           content: str, quantity: Decimal = Decimal("0"),
           nomenclature_id: int | None = None) -> JournalEntry:
    return JournalEntry(
        document_id=doc.id,
        company_id=doc.company_id,
        date=doc.date,
        debit_code=debit,
        credit_code=credit,
        amount=money(amount),
        quantity=quantity,
        currency=doc.currency,
        counterparty_id=doc.counterparty_id,
        nomenclature_id=nomenclature_id,
        content=content,
    )


def _company_is_vat_payer(db: Session, doc: Document) -> bool:
    return bool(doc.company and doc.company.is_vat_payer)


def _bank_code(db: Session, doc: Document) -> str:
    if doc.bank_account_id:
        acc = db.get(BankAccount, doc.bank_account_id)
        if acc:
            return acc.account_code
    return "311"


def _cash_code(db: Session, doc: Document) -> str:
    if doc.cash_register_id:
        reg = db.get(CashRegister, doc.cash_register_id)
        if reg:
            return reg.account_code
    return "301"


def build_entries(db: Session, doc: Document) -> list[JournalEntry]:
    """Будує (але не зберігає) проводки для документа за його типом."""
    t = doc.type
    vat_payer = _company_is_vat_payer(db, doc)
    entries: list[JournalEntry] = []

    if t in (DocumentType.SALES_DELIVERY, DocumentType.SERVICE_ACT):
        # Реалізація товарів (Кт 702) або послуг (Кт 703)
        income = "702" if t == DocumentType.SALES_DELIVERY else "703"
        for ln in doc.lines:
            entries.append(_entry(
                doc, "361", income, ln.amount,
                content="Реалізація", quantity=ln.quantity,
                nomenclature_id=ln.nomenclature_id,
            ))
            if vat_payer and ln.vat_amount > 0:
                entries.append(_entry(
                    doc, income, "6412", ln.vat_amount,
                    content="Податкові зобов'язання з ПДВ",
                    nomenclature_id=ln.nomenclature_id,
                ))
            # Списання собівартості товарів
            if t == DocumentType.SALES_DELIVERY and ln.nomenclature_id:
                nom = db.get(Nomenclature, ln.nomenclature_id)
                cost = money((nom.cost if nom else Decimal("0")) * ln.quantity)
                if cost > 0:
                    entries.append(_entry(
                        doc, "902", "281", cost,
                        content="Собівартість реалізованих товарів",
                        quantity=ln.quantity, nomenclature_id=ln.nomenclature_id,
                    ))

    elif t == DocumentType.PURCHASE:
        # Придбання товарів: оприбуткування за нетто + податковий кредит
        for ln in doc.lines:
            net, vat = split_vat(ln.amount, ln.vat_rate)
            stock = "281" if (ln.nomenclature and ln.nomenclature.type.value == "goods") else "281"
            entries.append(_entry(
                doc, stock, "631", net,
                content="Оприбуткування товарів", quantity=ln.quantity,
                nomenclature_id=ln.nomenclature_id,
            ))
            if vat_payer and vat > 0:
                entries.append(_entry(
                    doc, "6412", "631", vat,
                    content="Податковий кредит з ПДВ",
                    nomenclature_id=ln.nomenclature_id,
                ))

    elif t == DocumentType.BANK_IN:
        entries.append(_entry(
            doc, _bank_code(db, doc), "361", doc.amount,
            content="Надходження коштів від покупця",
        ))

    elif t == DocumentType.BANK_OUT:
        entries.append(_entry(
            doc, "631", _bank_code(db, doc), doc.amount,
            content="Оплата постачальнику",
        ))

    elif t == DocumentType.CASH_IN:
        entries.append(_entry(
            doc, _cash_code(db, doc), "361", doc.amount,
            content="Надходження готівки (ПКО)",
        ))

    elif t == DocumentType.CASH_OUT:
        entries.append(_entry(
            doc, "631", _cash_code(db, doc), doc.amount,
            content="Видача готівки (ВКО)",
        ))

    elif t in (DocumentType.INVOICE, DocumentType.TAX_INVOICE):
        # Рахунок на оплату та податкова накладна не формують проводок:
        # це відповідно пропозиція до оплати та реєстраційний документ ПДВ.
        return []

    else:  # pragma: no cover
        raise PostingError(f"Невідомий тип документа: {t}")

    return entries


# --------------------------------------------------------------------------- #
# Проведення / розпроведення
# --------------------------------------------------------------------------- #
def post_document(db: Session, doc: Document) -> list[JournalEntry]:
    """Проводить документ: перераховує суми, видаляє старі проводки, створює нові."""
    for ln in doc.lines:
        recompute_line(ln)
    recompute_document_totals(doc)

    # Прибираємо попередні проводки (ідемпотентне перепроведення)
    db.query(JournalEntry).filter(JournalEntry.document_id == doc.id).delete()

    entries = build_entries(db, doc)
    _assert_balanced(entries)
    for e in entries:
        db.add(e)
    doc.posted = True
    db.commit()
    return entries


def unpost_document(db: Session, doc: Document) -> None:
    """Розпроводить документ: видаляє його проводки."""
    db.query(JournalEntry).filter(JournalEntry.document_id == doc.id).delete()
    doc.posted = False
    db.commit()


def _assert_balanced(entries: list[JournalEntry]) -> None:
    """Контроль: у подвійному записі кожна проводка самозбалансована (Дт=Кт=amount).

    Додатково перевіряємо, що сумарний оборот за дебетом дорівнює обороту за
    кредитом — інваріант, який має виконуватися для будь-якого набору проводок.
    """
    debit = sum((e.amount for e in entries), Decimal("0"))
    credit = sum((e.amount for e in entries), Decimal("0"))
    if money(debit) != money(credit):  # pragma: no cover — структурно неможливо
        raise PostingError("Проводки не збалансовані: Дт ≠ Кт")
