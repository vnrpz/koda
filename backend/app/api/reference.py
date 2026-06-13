"""Маршрути довідників: компанії, рахунки, контрагенти, номенклатура."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Account, Company, Counterparty, Nomenclature, User
from ..schemas import (
    AccountOut,
    CompanyIn,
    CompanyOut,
    CounterpartyIn,
    CounterpartyOut,
    NomenclatureIn,
    NomenclatureOut,
)
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["reference"], dependencies=[Depends(get_current_user)])


# --- Компанії ---
@router.get("/companies", response_model=list[CompanyOut])
def list_companies(db: Session = Depends(get_db)):
    return db.query(Company).order_by(Company.name).all()


@router.post("/companies", response_model=CompanyOut)
def create_company(data: CompanyIn, db: Session = Depends(get_db)):
    company = Company(**data.model_dump())
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.put("/companies/{company_id}", response_model=CompanyOut)
def update_company(company_id: int, data: CompanyIn, db: Session = Depends(get_db)):
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(404, "Компанію не знайдено")
    for k, v in data.model_dump().items():
        setattr(company, k, v)
    db.commit()
    db.refresh(company)
    return company


# --- План рахунків ---
@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(Account).order_by(Account.code).all()


# --- Контрагенти ---
@router.get("/counterparties", response_model=list[CounterpartyOut])
def list_counterparties(q: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Counterparty)
    if q:
        query = query.filter(Counterparty.name.ilike(f"%{q}%"))
    return query.order_by(Counterparty.name).all()


@router.post("/counterparties", response_model=CounterpartyOut)
def create_counterparty(data: CounterpartyIn, db: Session = Depends(get_db)):
    cp = Counterparty(**data.model_dump())
    db.add(cp)
    db.commit()
    db.refresh(cp)
    return cp


@router.put("/counterparties/{cp_id}", response_model=CounterpartyOut)
def update_counterparty(cp_id: int, data: CounterpartyIn, db: Session = Depends(get_db)):
    cp = db.get(Counterparty, cp_id)
    if not cp:
        raise HTTPException(404, "Контрагента не знайдено")
    for k, v in data.model_dump().items():
        setattr(cp, k, v)
    db.commit()
    db.refresh(cp)
    return cp


# --- Номенклатура ---
@router.get("/nomenclature", response_model=list[NomenclatureOut])
def list_nomenclature(q: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Nomenclature)
    if q:
        query = query.filter(Nomenclature.name.ilike(f"%{q}%"))
    return query.order_by(Nomenclature.name).all()


@router.post("/nomenclature", response_model=NomenclatureOut)
def create_nomenclature(data: NomenclatureIn, db: Session = Depends(get_db)):
    nom = Nomenclature(**data.model_dump())
    db.add(nom)
    db.commit()
    db.refresh(nom)
    return nom


@router.put("/nomenclature/{nom_id}", response_model=NomenclatureOut)
def update_nomenclature(nom_id: int, data: NomenclatureIn, db: Session = Depends(get_db)):
    nom = db.get(Nomenclature, nom_id)
    if not nom:
        raise HTTPException(404, "Номенклатуру не знайдено")
    for k, v in data.model_dump().items():
        setattr(nom, k, v)
    db.commit()
    db.refresh(nom)
    return nom
