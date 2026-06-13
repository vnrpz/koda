"""Облікові звіти KODA: ОСВ, картка рахунку, журнал проводок, баланс."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Account, JournalEntry

ZERO = Decimal("0.00")


def _turnover(db: Session, company_id: int, date_from: date | None,
              date_to: date | None) -> dict[str, list[Decimal]]:
    """Повертає {код: [оборот_Дт, оборот_Кт]} за період [date_from; date_to]."""
    result: dict[str, list[Decimal]] = {}

    dq = db.query(JournalEntry.debit_code, func.sum(JournalEntry.amount)).filter(
        JournalEntry.company_id == company_id
    )
    cq = db.query(JournalEntry.credit_code, func.sum(JournalEntry.amount)).filter(
        JournalEntry.company_id == company_id
    )
    if date_from:
        dq = dq.filter(JournalEntry.date >= date_from)
        cq = cq.filter(JournalEntry.date >= date_from)
    if date_to:
        dq = dq.filter(JournalEntry.date <= date_to)
        cq = cq.filter(JournalEntry.date <= date_to)

    for code, total in dq.group_by(JournalEntry.debit_code):
        result.setdefault(code, [ZERO, ZERO])[0] = Decimal(total or 0)
    for code, total in cq.group_by(JournalEntry.credit_code):
        result.setdefault(code, [ZERO, ZERO])[1] = Decimal(total or 0)
    return result


def turnover_balance_sheet(db: Session, company_id: int,
                           date_from: date, date_to: date) -> list[dict]:
    """Оборотно-сальдова відомість (ОСВ).

    Для кожного рахунку: вхідне сальдо, обороти за період, вихідне сальдо.
    Сальдо подається у колонці Дт (якщо нетто Дт−Кт ≥ 0) або Кт.
    """
    opening = _turnover(db, company_id, None, _prev_day(date_from))
    period = _turnover(db, company_id, date_from, date_to)
    closing = _turnover(db, company_id, None, date_to)

    codes = sorted(set(opening) | set(period) | set(closing))
    names = {a.code: a.name for a in db.query(Account).all()}

    rows: list[dict] = []
    for code in codes:
        o_d, o_c = opening.get(code, [ZERO, ZERO])
        p_d, p_c = period.get(code, [ZERO, ZERO])
        c_d, c_c = closing.get(code, [ZERO, ZERO])
        open_net = o_d - o_c
        close_net = c_d - c_c
        rows.append({
            "code": code,
            "name": names.get(code, ""),
            "opening_debit": open_net if open_net > 0 else ZERO,
            "opening_credit": -open_net if open_net < 0 else ZERO,
            "turnover_debit": p_d,
            "turnover_credit": p_c,
            "closing_debit": close_net if close_net > 0 else ZERO,
            "closing_credit": -close_net if close_net < 0 else ZERO,
        })
    return rows


def account_card(db: Session, company_id: int, code: str,
                 date_from: date, date_to: date) -> dict:
    """Картка рахунку: рух і сальдо за конкретним рахунком."""
    opening = _turnover(db, company_id, None, _prev_day(date_from)).get(code, [ZERO, ZERO])
    open_balance = opening[0] - opening[1]

    entries = (
        db.query(JournalEntry)
        .filter(
            JournalEntry.company_id == company_id,
            JournalEntry.date >= date_from,
            JournalEntry.date <= date_to,
            (JournalEntry.debit_code == code) | (JournalEntry.credit_code == code),
        )
        .order_by(JournalEntry.date, JournalEntry.id)
        .all()
    )

    running = open_balance
    movements = []
    total_debit = total_credit = ZERO
    for e in entries:
        debit = e.amount if e.debit_code == code else ZERO
        credit = e.amount if e.credit_code == code else ZERO
        running += debit - credit
        total_debit += debit
        total_credit += credit
        movements.append({
            "id": e.id,
            "date": e.date.isoformat(),
            "document_id": e.document_id,
            "debit_code": e.debit_code,
            "credit_code": e.credit_code,
            "debit": debit,
            "credit": credit,
            "balance": running,
            "content": e.content,
        })

    return {
        "code": code,
        "opening_balance": open_balance,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "closing_balance": running,
        "movements": movements,
    }


def journal(db: Session, company_id: int, date_from: date, date_to: date) -> list[dict]:
    """Журнал проводок за період."""
    entries = (
        db.query(JournalEntry)
        .filter(
            JournalEntry.company_id == company_id,
            JournalEntry.date >= date_from,
            JournalEntry.date <= date_to,
        )
        .order_by(JournalEntry.date, JournalEntry.id)
        .all()
    )
    return [
        {
            "id": e.id,
            "date": e.date.isoformat(),
            "document_id": e.document_id,
            "debit_code": e.debit_code,
            "credit_code": e.credit_code,
            "amount": e.amount,
            "content": e.content,
        }
        for e in entries
    ]


def _net(balances: dict[str, list[Decimal]], *prefixes: str) -> Decimal:
    """Нетто-сальдо (Дт−Кт) за рахунками, код яких починається з prefixes."""
    total = ZERO
    for code, (d, c) in balances.items():
        if code.startswith(prefixes):
            total += d - c
    return total


def balance_sheet(db: Session, company_id: int, on_date: date) -> dict:
    """Спрощений Баланс (форма №1 НП(С)БО 1) — агрегація за класами рахунків."""
    bal = _turnover(db, company_id, None, on_date)

    fixed_assets = _net(bal, "10", "11", "12", "15") + _net(bal, "13")  # 13 пасивний → зменшує
    inventory = _net(bal, "20", "22", "23", "25", "26", "28")
    receivables = _net(bal, "36", "37", "34")
    cash = _net(bal, "30", "31", "33")
    other_assets = _net(bal, "14", "38", "39")
    assets_total = fixed_assets + inventory + receivables + cash + other_assets

    equity = _net(bal, "40", "41", "42", "43", "44", "45", "46")
    long_liabilities = _net(bal, "50", "51", "52", "55")
    short_liabilities = _net(bal, "60", "62", "63", "64", "65", "66", "68", "69")
    # Пасиви — нетто Кт−Дт, тому інвертуємо знак.
    equity = -equity
    long_liabilities = -long_liabilities
    short_liabilities = -short_liabilities

    # Нерозподілений фінансовий результат поточного періоду (ще не закритий на 44):
    # доходи (класи 7) мінус витрати (класи 8, 9). Додаємо до власного капіталу,
    # щоб баланс зводився до закриття місяця.
    income = -_net(bal, "70", "71", "72", "73", "74")
    expenses = _net(bal, "79", "80", "81", "82", "83", "84", "85",
                    "90", "91", "92", "93", "94", "95", "96", "97", "98", "99")
    financial_result = income - expenses
    equity += financial_result

    liabilities_total = equity + long_liabilities + short_liabilities

    return {
        "on_date": on_date.isoformat(),
        "assets": {
            "fixed_assets": fixed_assets,
            "inventory": inventory,
            "receivables": receivables,
            "cash": cash,
            "other": other_assets,
            "total": assets_total,
        },
        "liabilities": {
            "equity": equity,
            "financial_result": financial_result,
            "long_term": long_liabilities,
            "short_term": short_liabilities,
            "total": liabilities_total,
        },
        "balanced": abs(assets_total - liabilities_total) < Decimal("0.01"),
    }


def _prev_day(d: date) -> date:
    from datetime import timedelta

    return d - timedelta(days=1)
