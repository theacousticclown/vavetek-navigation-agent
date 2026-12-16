import copy
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from agent.llm import get_llm
from run import load_scene, parse_request, solve

BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "datasets"

app = FastAPI(
    title="Vavetek 3D Navigation Agent API",
    version="1.0.0",
    description="Generates and validates candidate 3D navigation routes."
)

class SolveRequest(BaseModel):
    scene_id: str = Field(default="case_a", pattern=r"^case_[abc]$")
    request: str = Field(min_length=1, max_length=2000)
    session: Optional[Dict[str, Any]] = None

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE_DIR / "web" / "index.html")

@app.get("/api")
def api_info():
    return {"name": "Vavetek 3D Navigation Agent API", "status": "online", "docs": "/docs", "health": "/health", "ui": "/"}

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.get("/scenes")
def scenes():
    return {"scenes": ["case_a", "case_b", "case_c"]}

@app.post("/solve")
def solve_route(payload: SolveRequest):
    scene_path = DATASET_DIR / f"{payload.scene_id}.json"
    try:
        scene = load_scene(str(scene_path))
        state = copy.deepcopy(payload.session)
        state = parse_request(payload.request, scene, state, scene_path=str(scene_path))
        active_scene = state["scene"]
        active_scene["preference"] = state["preference"]
        result = solve(active_scene, payload.request, get_llm())
        result["session"] = state
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
