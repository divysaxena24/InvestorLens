import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.chat import router as chat_router
from app.api.routes.comparison import router as comparison_router
from app.api.routes.documents import router as documents_router
from app.api.routes.financial_kpis import router as financial_kpis_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

app = FastAPI(
    title="InvestorLens API",
    description="AI-powered financial research and intelligence platform",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3002",
        "http://127.0.0.1:3002",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents_router, prefix="/api/v1")
app.include_router(chat_router, prefix="/api/v1")
app.include_router(financial_kpis_router, prefix="/api/v1")
app.include_router(comparison_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "message": "Welcome to InvestorLens API",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "InvestorLens API",
        "version": "0.1.0",
    }
