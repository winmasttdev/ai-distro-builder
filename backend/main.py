import os
import uuid
import asyncio
import subprocess
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import Dict, Any, List
from sse_starlette.sse import EventSourceResponse

from ollama_client import OllamaClient
from builder import DistroBuilder

# Paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILDS_DIR = os.path.join(BASE_DIR, "builds")
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

os.makedirs(BUILDS_DIR, exist_ok=True)
os.makedirs(FRONTEND_DIR, exist_ok=True)

# App Setup
app = FastAPI(title="Automatic AI Distro Builder API")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ollama = OllamaClient()
builder = DistroBuilder(builds_dir=BUILDS_DIR)

# In-memory storage for build metadata (plans)
build_metadata: Dict[str, Dict[str, Any]] = {}

# Pydantic Schemas
class GenerateRequest(BaseModel):
    prompt: str
    model: str

class BuildRequest(BaseModel):
    plan: Dict[str, Any]

class ImportRequest(BaseModel):
    build_id: str
    distro_name: str

class LaunchRequest(BaseModel):
    distro_name: str

@app.get("/api/models")
def get_models():
    """Fetch available local Ollama models."""
    models = ollama.get_local_models()
    return {"models": models}

@app.post("/api/generate-plan")
def generate_plan(request: GenerateRequest):
    """Generate distro plan using the specified local Ollama model."""
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    if not request.model:
        raise HTTPException(status_code=400, detail="Model must be specified")
    
    plan = ollama.generate_distro_plan(request.prompt, request.model)
    return plan

@app.post("/api/build")
def start_build(request: BuildRequest):
    """Trigger the build pipeline inside WSL."""
    build_id = str(uuid.uuid4())
    plan = request.plan
    
    # Store plan metadata
    build_metadata[build_id] = {
        "plan": plan,
        "status": "running",
        "created_at": asyncio.get_event_loop().time()
    }
    
    # Start background build
    builder.start_build(build_id, plan)
    
    return {
        "build_id": build_id,
        "status": "running"
    }

@app.get("/api/build/status/{build_id}")
def get_build_status(build_id: str):
    """Query build status."""
    status = builder.get_build_status(build_id)
    if status == "unknown":
        raise HTTPException(status_code=404, detail="Build not found")
    return {"build_id": build_id, "status": status}

@app.get("/api/build/logs/{build_id}")
async def get_build_logs(build_id: str):
    """Stream build output logs in real-time via Server-Sent Events (SSE)."""
    status = builder.get_build_status(build_id)
    if status == "unknown":
        raise HTTPException(status_code=404, detail="Build not found")

    async def log_generator():
        log_path = os.path.join(BUILDS_DIR, f"{build_id}.log")
        
        # Wait up to 10 seconds for the log file to be created
        retries = 0
        while not os.path.exists(log_path) and retries < 20:
            await asyncio.sleep(0.5)
            retries += 1
            
        if not os.path.exists(log_path):
            yield {"event": "log", "data": "Error: Build log file was not generated."}
            yield {"event": "end", "data": "failed"}
            return

        # Tail the log file
        with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
            while True:
                line = f.readline()
                if line:
                    yield {"event": "log", "data": line.rstrip("\n")}
                else:
                    # Check if build completed
                    current_status = builder.get_build_status(build_id)
                    if current_status != "running":
                        # Read remaining lines
                        remaining = f.readlines()
                        for r_line in remaining:
                            yield {"event": "log", "data": r_line.rstrip("\n")}
                        yield {"event": "end", "data": current_status}
                        break
                    await asyncio.sleep(0.3)

    return EventSourceResponse(log_generator())

@app.post("/api/import")
def import_distro(request: ImportRequest):
    """Import the built tarball into WSL."""
    tar_path = os.path.join(BUILDS_DIR, f"{request.build_id}.tar.gz")
    if not os.path.exists(tar_path):
        raise HTTPException(status_code=400, detail="Tarball not found for this build ID.")
    
    # Check if distro name contains alphanumeric characters/hyphens only
    clean_name = "".join(c for c in request.distro_name if c.isalnum() or c in "-_").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Invalid distribution name.")

    # Target directory for WSL installation
    user_home = os.path.expanduser("~")
    install_dir = os.path.join(user_home, "WSL", clean_name)
    os.makedirs(install_dir, exist_ok=True)
    
    # Command: wsl --import <name> <dir> <tarball>
    import_cmd = ["wsl", "--import", clean_name, install_dir, tar_path]
    
    try:
        res = subprocess.run(import_cmd, capture_output=True, text=True, timeout=180)
        if res.returncode == 0:
            return {"status": "success", "message": f"Successfully imported '{clean_name}'."}
        else:
            raise HTTPException(status_code=500, detail=f"WSL import failed: {res.stderr or res.stdout}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to execute WSL import: {str(e)}")

@app.get("/api/distros")
def list_distros():
    """List all registered WSL distributions."""
    try:
        res = subprocess.run(["wsl", "--list", "--verbose"], capture_output=True, text=True, timeout=10)
        # Parse the output
        distros = []
        if res.returncode == 0:
            lines = res.stdout.strip().split("\n")
            if len(lines) > 1:
                # First line is headers
                for line in lines[1:]:
                    parts = line.split()
                    if len(parts) >= 3:
                        # Check if default marker '*' is present
                        default = parts[0] == "*"
                        name = parts[1] if default else parts[0]
                        state = parts[2] if default else parts[1]
                        version = parts[3] if default else parts[2]
                        
                        distros.append({
                            "name": name,
                            "state": state,
                            "version": version,
                            "is_default": default
                        })
        return {"distros": distros}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to list WSL distros: {str(e)}")

@app.post("/api/launch")
def launch_distro(request: LaunchRequest):
    """Launch the distribution in a new console window."""
    try:
        # Start WSL distro in a separate console window using cmd start
        cmd = ["cmd", "/c", "start", "wsl", "-d", request.distro_name]
        subprocess.Popen(cmd)
        return {"status": "success", "message": f"Launched terminal window for {request.distro_name}."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to launch distro: {str(e)}")

# Mount frontend files
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/")
def read_root():
    """Serve the index page."""
    index_file = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "AI Distro Builder backend running. Frontend index.html not found."}
