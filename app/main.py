from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import os
from dotenv import load_dotenv
from .whatsapp_interface import router as whatsapp_router
from .database import db
import google.generativeai as genai

load_dotenv()

app = FastAPI(title="888 Auto Spares - WhatsApp AI")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Configure Gemini
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Include routers
app.include_router(whatsapp_router, prefix="", tags=["WhatsApp"])

@app.get("/health")
async def health_check():
    """Health check"""
    db_status = db.test_connection()
    return {
        "status": "healthy",
        "database": "connected" if db_status else "disconnected",
        "service": "888 Auto Spares WhatsApp AI"
    }

@app.on_event("startup")
async def startup():
    """Startup event"""
    print("🚀 888 Auto Spares WhatsApp AI starting...")
    print(f"📊 Database: {'✅ Connected' if db.test_connection() else '❌ Disconnected'}")