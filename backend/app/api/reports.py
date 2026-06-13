"""Маршрути облікових звітів."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..security import get_current_user
from ..services import reports

router = APIRouter(prefix="/api/reports", tags=["reports"],
                   dependencies=[Depends(get_current_user)])


@router.get("/turnover-balance")
def turnover_balance(company_id: int, date_from: date, date_to: date,
                     db: Session = Depends(get_db)):
    """Оборотно-сальдова відомість (ОСВ)."""
    return reports.turnover_balance_sheet(db, company_id, date_from, date_to)


@router.get("/account-card")
def account_card(company_id: int, code: str, date_from: date, date_to: date,
                 db: Session = Depends(get_db)):
    """Картка рахунку."""
    return reports.account_card(db, company_id, code, date_from, date_to)


@router.get("/journal")
def journal(company_id: int, date_from: date, date_to: date,
            db: Session = Depends(get_db)):
    """Журнал проводок."""
    return reports.journal(db, company_id, date_from, date_to)


@router.get("/balance-sheet")
def balance_sheet(company_id: int, on_date: date, db: Session = Depends(get_db)):
    """Баланс (форма №1, агрегований)."""
    return reports.balance_sheet(db, company_id, on_date)
