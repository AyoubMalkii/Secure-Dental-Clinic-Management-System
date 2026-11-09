"""Patient documents and X-rays (FR-09, SR-10, T-05): files never leave storage without the access policy."""
from typing import Literal
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from ..config import get_settings
from ..database import get_db
from ..dependencies import current_user
from ..models import Document
from ..policies import PatientAccessPolicy, get_patient_or_404
from ..schemas import PathId
from ..services import files
from ..services.audit import record_event

router = APIRouter(prefix="/api/v1", tags=["documents"], dependencies=[Depends(current_user)])


def document_view(d: Document) -> dict:
    return {"id": d.id, "patient_id": d.patient_id, "category": d.category, "original_name": d.original_name,
            "content_type": d.content_type, "size_bytes": d.size_bytes, "scan_status": d.scan_status, "uploaded_at": d.uploaded_at}


@router.post("/patients/{patient_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(patient_id: PathId, request: Request, file: UploadFile = File(...),
                          category: Literal["xray", "medical_report", "prescription", "other"] = Form(...), db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_upload_document(patient), patient, "upload_document")
    data = await file.read(get_settings().max_upload_bytes + 1)  # never read more than the limit
    try:
        clean = files.validate_upload(file.filename, data)
    except files.UploadRejected as rejected:
        record_event(db, user, "document_rejected", "patient", str(patient.id), new_value=rejected.reason, outcome="denied")
        raise HTTPException(status_code=rejected.status_code, detail=rejected.detail)
    stored_name = files.store(clean)
    document = Document(patient_id=patient.id, uploaded_by=user.id, category=category, original_name=files.safe_display_name(file.filename),
                        stored_name=stored_name, content_type=clean.content_type, size_bytes=len(clean.data), scan_status=clean.scan_status)
    db.add(document); db.commit(); db.refresh(document)
    record_event(db, user, "document_uploaded", "document", str(document.id), new_value=f"patient {patient.id} {category} {clean.scan_status}")
    return document_view(document)


@router.get("/patients/{patient_id}/documents")
def list_documents(patient_id: PathId, request: Request, db: Session = Depends(get_db)):
    user = request.state.user; patient = get_patient_or_404(db, patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_documents(patient), patient, "list_documents")
    return [document_view(d) for d in db.query(Document).filter(Document.patient_id == patient.id).order_by(Document.id.desc()).all()]


@router.get("/documents/{document_id}")
def download_document(document_id: PathId, request: Request, db: Session = Depends(get_db)):
    """The only way to obtain a file: there is no static or direct URL to the storage folder (T-05)."""
    user = request.state.user; document = db.get(Document, document_id)
    if not document: raise HTTPException(status_code=404, detail="Document not found")
    patient = get_patient_or_404(db, document.patient_id); policy = PatientAccessPolicy(db, user)
    policy.require(policy.can_view_documents(patient), patient, "download_document")
    record_event(db, user, "document_download", "document", str(document.id))
    extension = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}[document.content_type]
    return FileResponse(files.stored_path(document.stored_name), media_type=document.content_type,
                        filename=f"document-{document.id}.{extension}", content_disposition_type="attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
