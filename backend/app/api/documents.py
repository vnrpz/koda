"""Маршрути первинних документів та їх проведення."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Document, DocumentLine, DocumentType, Nomenclature, User
from ..schemas import DocumentIn, DocumentOut
from ..security import get_current_user
from ..services import posting

router = APIRouter(prefix="/api/documents", tags=["documents"],
                   dependencies=[Depends(get_current_user)])


@router.get("", response_model=list[DocumentOut])
def list_documents(company_id: int | None = None, type: DocumentType | None = None,
                   db: Session = Depends(get_db)):
    query = db.query(Document)
    if company_id:
        query = query.filter(Document.company_id == company_id)
    if type:
        query = query.filter(Document.type == type)
    return query.order_by(Document.date.desc(), Document.id.desc()).all()


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не знайдено")
    return doc


@router.post("", response_model=DocumentOut)
def create_document(data: DocumentIn, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude={"lines"})
    doc = Document(**payload)
    for ln in data.lines:
        line = DocumentLine(**ln.model_dump())
        # Якщо ціну не задано — беремо з номенклатури.
        if line.price == 0 and line.nomenclature_id:
            nom = db.get(Nomenclature, line.nomenclature_id)
            if nom:
                line.price = nom.price
                line.vat_rate = nom.vat_rate
        posting.recompute_line(line)
        doc.lines.append(line)
    posting.recompute_document_totals(doc)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


@router.put("/{doc_id}", response_model=DocumentOut)
def update_document(doc_id: int, data: DocumentIn, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не знайдено")
    if doc.posted:
        raise HTTPException(400, "Спершу розпроведіть документ")
    for k, v in data.model_dump(exclude={"lines"}).items():
        setattr(doc, k, v)
    doc.lines.clear()
    db.flush()
    for ln in data.lines:
        line = DocumentLine(**ln.model_dump())
        if line.price == 0 and line.nomenclature_id:
            nom = db.get(Nomenclature, line.nomenclature_id)
            if nom:
                line.price = nom.price
                line.vat_rate = nom.vat_rate
        posting.recompute_line(line)
        doc.lines.append(line)
    posting.recompute_document_totals(doc)
    db.commit()
    db.refresh(doc)
    return doc


@router.post("/{doc_id}/post", response_model=DocumentOut)
def post_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не знайдено")
    try:
        posting.post_document(db, doc)
    except posting.PostingError as exc:
        raise HTTPException(400, str(exc))
    db.refresh(doc)
    return doc


@router.post("/{doc_id}/unpost", response_model=DocumentOut)
def unpost_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не знайдено")
    posting.unpost_document(db, doc)
    db.refresh(doc)
    return doc


@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Документ не знайдено")
    db.delete(doc)
    db.commit()
    return {"deleted": doc_id}
