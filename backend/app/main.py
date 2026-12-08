from pathlib import Path
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.auth.exceptions import GoogleAuthError
from groq import APIError
from gspread.exceptions import GSpreadException
from pydantic import BaseModel
from requests import RequestException

from . import sheets
from .workflow import workflow


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")
FRONTEND_DIR = PROJECT_ROOT / "frontend"
app = FastAPI(title="BrandFlow AI")
app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")


class GenerateRequest(BaseModel):
    product_id: str


class ReviewRequest(BaseModel):
    status: Literal["Approved", "Changes requested"]


@app.exception_handler(KeyError)
@app.exception_handler(FileNotFoundError)
async def configuration_error(request: Request, error: Exception):
    return JSONResponse({"detail": "Check the server credentials and environment variables in the README."}, 503)


@app.exception_handler(LookupError)
async def missing_item(request: Request, error: LookupError):
    return JSONResponse({"detail": str(error)}, 404)


@app.exception_handler(ValueError)
async def invalid_data(request: Request, error: ValueError):
    return JSONResponse({"detail": str(error)}, 422)


@app.exception_handler(APIError)
async def groq_error(request: Request, error: APIError):
    return JSONResponse({"detail": "Groq could not generate content. Check your key and quota, then retry."}, 502)


@app.exception_handler(GSpreadException)
@app.exception_handler(GoogleAuthError)
@app.exception_handler(RequestException)
@app.exception_handler(PermissionError)
async def sheets_error(request: Request, error: Exception):
    return JSONResponse({"detail": "Google Sheets is unavailable. Check access and refresh before retrying."}, 502)


@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/products")
def list_products():
    return sheets.products()


@app.get("/api/drafts")
def list_drafts():
    return sheets.drafts()


@app.post("/api/drafts", status_code=201)
def generate_draft(body: GenerateRequest):
    return workflow.invoke({"product_id": body.product_id})["draft"]


@app.patch("/api/drafts/{draft_id}")
def review_draft(draft_id: UUID, body: ReviewRequest):
    sheets.review_draft(str(draft_id), body.status)
    return {"status": body.status}
