import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from .database import engine, Base, SessionLocal
from .models import Patent
from .routers import auth, patents
from .vector_search import PatentEmbedder, PatentSearchIndex
from .analysis_agent import PatentAnalysisAgent
from .seed_data import seed_patents

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FastAPI Lifespan management
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing application services...")
    
    # 1. Ensure DB schemas are created
    Base.metadata.create_all(bind=engine)
    logger.info("Database schemas created/verified.")

    # 2. Instantiate and cache ML / Embedding components
    try:
        embedder = PatentEmbedder()
        search_index = PatentSearchIndex(embedder)
        analysis_agent = PatentAnalysisAgent()
        
        app.state.embedder = embedder
        app.state.search_index = search_index
        app.state.analysis_agent = analysis_agent
        logger.info("Semantic Search and AI analysis models initialized successfully.")
        
        # 3. Seed Database with initial patent corpus if empty
        db = SessionLocal()
        try:
            seed_patents(db, search_index)
        finally:
            db.close()
            
    except Exception as e:
        logger.critical(f"Critical failure initializing application services: {e}", exc_info=True)
        # Note: We don't crash the server so the developer can see errors via health check endpoint or logs
        app.state.embedder = None
        app.state.search_index = None
        app.state.analysis_agent = None

    yield
    logger.info("Shutting down application...")

# Initialize FastAPI app
app = FastAPI(
    title="AI-Based Patent Novelty Checker API",
    description="API supporting semantic similarity search and LLM evaluation of patent novelty.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Set to frontend domain in production (e.g. http://localhost:5173)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Sub-routers
app.include_router(auth.router)
app.include_router(patents.router)

@app.get("/api/health")
def health_check():
    status_db = "Healthy"
    try:
        db = SessionLocal()
        db.execute(Base.metadata.tables["patents"].select().limit(1))
        db.close()
    except Exception as e:
        status_db = f"Unhealthy: {str(e)}"

    services_ready = (
        hasattr(app.state, "embedder") and app.state.embedder is not None and
        hasattr(app.state, "search_index") and app.state.search_index is not None and
        hasattr(app.state, "analysis_agent") and app.state.analysis_agent is not None
    )

    return {
        "status": "Healthy" if (status_db == "Healthy" and services_ready) else "Degraded",
        "database": status_db,
        "services_initialized": services_ready,
        "patent_count": get_patent_count_safely()
    }

def get_patent_count_safely():
    try:
        db = SessionLocal()
        count = db.query(Patent).count()
        db.close()
        return count
    except Exception:
        return 0
