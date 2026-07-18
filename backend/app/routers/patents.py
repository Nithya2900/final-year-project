import json
import logging
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
from ..database import get_db
from ..models import Patent, NoveltyReport, User
from .auth import get_current_user
from ..pdf_generator import generate_pdf

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/patents", tags=["patents"])

# Pydantic schemas
class InventionSubmit(BaseModel):
    title: str
    description: str

class PatentSchema(BaseModel):
    id: int
    patent_id: str
    title: str
    abstract: str
    claims: Optional[str] = None
    classification: Optional[str] = None
    publication_date: Optional[str] = None
    inventors: Optional[str] = None

    class Config:
        from_attributes = True

class PatentCreateSchema(BaseModel):
    patent_id: str
    title: str
    abstract: str
    claims: Optional[str] = None
    description: Optional[str] = None
    classification: Optional[str] = None
    publication_date: Optional[str] = None
    inventors: Optional[str] = None

class ReportResponse(BaseModel):
    id: int
    invention_title: str
    invention_description: str
    novelty_score: int
    detailed_report: dict  # JSON parsed dict
    created_at: str

    class Config:
        from_attributes = True


# Helper function to format reports
def format_report_response(report: NoveltyReport) -> dict:
    try:
        detailed = json.loads(report.detailed_report)
    except Exception:
        detailed = {"error": "Failed to parse detailed analysis"}
        
    return {
        "id": report.id,
        "invention_title": report.invention_title,
        "invention_description": report.invention_description,
        "novelty_score": report.novelty_score,
        "detailed_report": detailed,
        "created_at": report.created_at.isoformat()
    }


# Endpoints
@router.post("/check", response_model=dict)
def check_novelty(
    payload: InventionSubmit,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not payload.title or not payload.description:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invention title and description are required."
        )

    # Retrieve instances from application state
    search_index = request.app.state.search_index
    analysis_agent = request.app.state.analysis_agent

    # 1. Search FAISS index for semantic similarity
    combined_query = f"{payload.title}\n\n{payload.description}"
    search_results = search_index.search(combined_query, k=5)

    similar_patents_data = []
    
    # 2. Retrieve patent metadata from database
    for db_id, score in search_results:
        patent = db.query(Patent).filter(Patent.id == db_id).first()
        if patent:
            similar_patents_data.append({
                "patent_id": patent.patent_id,
                "title": patent.title,
                "abstract": patent.abstract,
                "claims": patent.claims or "",
                "classification": patent.classification or "",
                "publication_date": patent.publication_date or "",
                "inventors": patent.inventors or "",
                "similarity_score": score
            })

    # 3. Call Gemini analysis agent
    analysis_result = analysis_agent.analyze_novelty(
        title=payload.title,
        description=payload.description,
        similar_patents=similar_patents_data
    )

    novelty_score = analysis_result.get("novelty_score", 50)

    # 4. Save report in DB
    new_report = NoveltyReport(
        user_id=current_user.id,
        invention_title=payload.title,
        invention_description=payload.description,
        novelty_score=novelty_score,
        detailed_report=json.dumps(analysis_result)
    )
    db.add(new_report)
    db.commit()
    db.refresh(new_report)

    return format_report_response(new_report)


@router.get("/reports", response_model=List[dict])
def get_user_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    reports = db.query(NoveltyReport).filter(NoveltyReport.user_id == current_user.id).order_by(NoveltyReport.created_at.desc()).all()
    return [format_report_response(r) for r in reports]


@router.get("/reports/{report_id}", response_model=dict)
def get_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    report = db.query(NoveltyReport).filter(
        NoveltyReport.id == report_id,
        NoveltyReport.user_id == current_user.id
    ).first()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Novelty report not found"
        )
        
    return format_report_response(report)


@router.get("/reports/{report_id}/pdf")
def get_report_pdf(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    report = db.query(NoveltyReport).filter(
        NoveltyReport.id == report_id,
        NoveltyReport.user_id == current_user.id
    ).first()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Novelty report not found"
        )
        
    formatted = format_report_response(report)
    pdf_bytes = generate_pdf(formatted)
    
    # Return as an attachment
    safe_title = "".join([c if c.isalnum() or c in " -_" else "_" for c in report.invention_title])
    filename = f"Novelty-Report-{safe_title[:30]}.pdf"
    
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@router.post("/ingest", response_model=PatentSchema, status_code=status.HTTP_201_CREATED)
def ingest_patent(
    payload: PatentCreateSchema,
    request: Request,
    db: Session = Depends(get_db)
):
    # Check if patent already exists
    existing = db.query(Patent).filter(Patent.patent_id == payload.patent_id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patent ID already exists in database."
        )

    # Insert into database
    new_patent = Patent(
        patent_id=payload.patent_id,
        title=payload.title,
        abstract=payload.abstract,
        claims=payload.claims,
        description=payload.description,
        classification=payload.classification,
        publication_date=payload.publication_date,
        inventors=payload.inventors
    )
    db.add(new_patent)
    db.commit()
    db.refresh(new_patent)

    # Index in FAISS
    search_index = request.app.state.search_index
    combined_text = f"{new_patent.title}\n\n{new_patent.abstract}"
    search_index.add_patents([{
        "id": new_patent.id,
        "text": combined_text
    }])

    return new_patent
