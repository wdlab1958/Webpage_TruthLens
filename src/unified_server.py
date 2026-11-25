"""
unified_server.py - Unified FastAPI + Gradio Server

This script combines the TruthLens FastAPI backend and Gradio frontend
into a single application running on a single port.
"""

import sys
import os
from pathlib import Path

# Add src to sys.path if running from root
src_path = str(Path(__file__).parent)
if src_path not in sys.path:
    sys.path.append(src_path)

import gradio as gr
from fastapi import FastAPI
from loguru import logger

# Import FastAPI app and Gradio UI creation function
from api_server import app as fastapi_app
from ui_gradio import create_ui

def create_unified_app():
    """
    Mounts Gradio UI into the FastAPI application.
    """
    logger.info("Initializing Unified Server...")
    
    # Create Gradio UI
    ui = create_ui()
    
    # Mount Gradio UI on the FastAPI app
    # We mount it at the root "/" so that the UI is the main entry point
    # FastAPI's existing routes (/health, /detect/*, /docs) will still work
    app = gr.mount_gradio_app(fastapi_app, ui, path="/")
    
    return app

# The final unified app instance
app = create_unified_app()

if __name__ == "__main__":
    import uvicorn

    # 2026-11-26: legacy unauthenticated entry point — disabled unless explicitly enabled for development
    if os.getenv("TRUTHLENS_DEV_ENABLE_LEGACY_UI", "0").strip().lower() not in ("1", "true", "yes"):
        sys.stderr.write("[TruthLens] src/unified_server.py is a legacy, UNAUTHENTICATED entry point and is disabled "
                         "by default. For local development only: TRUTHLENS_DEV_ENABLE_LEGACY_UI=1\n")
        raise SystemExit(2)
    logger.warning("!!! [DEV] legacy UNAUTHENTICATED unified server enabled — never expose this to a network !!!")
    logger.info("Starting TruthLens Unified Server on http://127.0.0.1:8000")
    logger.info("Gradio UI: http://localhost:8000/")
    logger.info("API Docs: http://localhost:8000/docs")
    
    uvicorn.run(
        "unified_server:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        log_level="info"
    )
