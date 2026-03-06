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
from api.server import app as fastapi_app
from api.ui_gradio import create_ui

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
    
    logger.info("Starting TruthLens Unified Server on http://0.0.0.0:8000")
    logger.info("Gradio UI: http://localhost:8000/")
    logger.info("API Docs: http://localhost:8000/docs")
    
    uvicorn.run(
        "unified_server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
