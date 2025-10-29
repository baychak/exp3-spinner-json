# --- Автооткрытие браузера при запуске ---

import sys
import webbrowser
import time
import threading

# --- Автооткрытие браузера при запуске ---
def open_browser_later(url, delay=1.5):
    def _open():
        time.sleep(delay)
        webbrowser.open(url)
    threading.Thread(target=_open, daemon=True).start()

if __name__ == "__main__":
    port = 8000
    url = f"http://127.0.0.1:{port}/static/index.html"
    open_browser_later(url)
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=port, reload=True)
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime, timezone
import math
import random
import threading
import os
import json

STATE_PATH = os.environ.get("SPINNER_STATE_PATH", "data/state.json")
os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)

# ----------------- Models -----------------

class Params(BaseModel):
    gamma: float = 0.10    # exploration mix
    eta: float = 0.50      # learning rate
    lambda_: float = Field(0.01, alias="lambda")  # forgetting
    draw_value: float = 0.5
    epsilon: float = 1e-9

    class Config:
        populate_by_name = True

class Strategy(BaseModel):
    id: int
    name: str
    L: float = 0.0
    plays: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0

class Pending(BaseModel):
    chosen_id: int
    timestamp: str  # ISO

class State(BaseModel):
    strategies: List[Strategy]
    params: Params
    pending: Optional[Pending] = None

# Responses / Requests
class StateOut(BaseModel):
    strategies: List[Dict]
    params: Params

class SpinResponse(BaseModel):
    chosen_id: int
    p: List[float]
    spin_angle_deg: float
    timestamp: str

class ResultRequest(BaseModel):
    chosen_id: int
    outcome: str  # "win" | "loss" | "draw"

class ParamsIn(BaseModel):
    gamma: float
    eta: float
    lambda_: float = Field(..., alias="lambda")
    draw_value: float

    class Config:
        populate_by_name = True

class StrategyMutation(BaseModel):
    action: str  # add | rename | delete | reset_weights
    payload: Optional[Dict] = None

# ----------------- Repo -----------------

_lock = threading.Lock()

def _default_state() -> State:
    names = ["Deck A", "Deck B", "Deck C", "Deck D"]
    strategies = [Strategy(id=i, name=names[i]) for i in range(4)]
    params = Params()
    return State(strategies=strategies, params=params, pending=None)

def _load_state() -> State:
    if not os.path.exists(STATE_PATH):
        st = _default_state()
        _save_state(st)
        return st
    with _lock:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    # Backward compatibility for "lambda" key
    if "params" in data and "lambda" in data["params"]:
        data["params"]["lambda_"] = data["params"].pop("lambda")
    return State(**data)

def _save_state(state: State) -> None:
    with _lock:
        payload = json.loads(state.model_dump_json(by_alias=True, exclude_none=True))
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

# ----------------- Bandit core -----------------

def softmax_probs(L: List[float], gamma: float) -> List[float]:
    k = len(L)
    if k == 0:
        return []
    maxL = max(L)
    exps = [math.exp(max(-50.0, min(50.0, Li - maxL))) for Li in L]
    Z = sum(exps) or 1.0
    mix = gamma / k
    base = 1.0 - gamma
    return [base * (e / Z) + mix for e in exps]

def sample_index(p: List[float]) -> int:
    r = random.random()
    cum = 0.0
    for i, pi in enumerate(p):
        cum += pi
        if r <= cum:
            return i
    return len(p) - 1

def compute_spin_angle(p: List[float], chosen_idx: int) -> float:
    """Return a large absolute rotation angle in degrees so that
    the fixed pointer at 0° lands within the chosen sector.

    We define 0° at 12 o'clock; wheel rotates clockwise by angle.
    """
    total_deg = 360.0
    cum = 0.0
    starts = []
    for pi in p:
        starts.append(cum * total_deg)
        cum += pi
    # Sector for chosen
    start = starts[chosen_idx]
    span = p[chosen_idx] * total_deg
    # Pick a point somewhere inside the sector, away from borders
    inner_margin = min(6.0, span * 0.2)  # at most 6 degrees or 20% of the span
    target_in_sector = start + inner_margin + (span - 2 * inner_margin) * random.random()
    # We define 0° at 12 o'clock and draw sectors starting at 12 o'clock clockwise.
    # To land the chosen point (at absolute angle 'target_in_sector') under the fixed top pointer,
    # rotate the wheel by: angle = rotations*360 - target_in_sector (clockwise net, modulo 360 equivalent to -target).
    rotations = random.randint(4, 7)
    angle = rotations * 360.0 - target_in_sector
    return angle

def recalc_p_and_attach(state: State) -> List[float]:
    L = [s.L for s in state.strategies]
    p = softmax_probs(L, state.params.gamma)
    return p

# ----------------- FastAPI app -----------------


app = FastAPI(title="EXP3 Spinner (JSON)")

# Serve static files
app.mount("/static", StaticFiles(directory="static"), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def _find_index_by_id(state: State, sid: int) -> int:
    for i, s in enumerate(state.strategies):
        if s.id == sid:
            return i
    return -1

@app.get("/state", response_model=StateOut)
def get_state():
    state = _load_state()
    p = recalc_p_and_attach(state)
    out_strats = []
    for i, s in enumerate(state.strategies):
        out_strats.append({
            "id": s.id, "name": s.name, "L": s.L,
            "p": p[i] if i < len(p) else 0.0,
            "plays": s.plays, "wins": s.wins, "losses": s.losses, "draws": s.draws
        })
    return {"strategies": out_strats, "params": state.params}

@app.post("/spin", response_model=SpinResponse)
def spin():
    state = _load_state()
    if len(state.strategies) < 2:
        raise HTTPException(400, "Add at least two strategies.")
    p = recalc_p_and_attach(state)
    idx = sample_index(p)
    chosen_id = state.strategies[idx].id
    angle = compute_spin_angle(p, idx)
    state.pending = Pending(chosen_id=chosen_id, timestamp=datetime.now(timezone.utc).isoformat())
    _save_state(state)
    return SpinResponse(chosen_id=chosen_id, p=p, spin_angle_deg=angle, timestamp=state.pending.timestamp)

@app.post("/result", response_model=StateOut)
def post_result(req: ResultRequest):
    if req.outcome not in ("win", "loss", "draw"):
        raise HTTPException(400, "Outcome must be 'win' | 'loss' | 'draw'.")

    state = _load_state()
    if state.pending is None:
        raise HTTPException(400, "No pending spin. Press Spin first.")
    if req.chosen_id != state.pending.chosen_id:
        raise HTTPException(400, "Mismatched chosen_id for the pending spin.")

    # Get indices and parameters
    idx = _find_index_by_id(state, req.chosen_id)
    if idx < 0:
        raise HTTPException(400, "Strategy not found.")

    params = state.params
    p = recalc_p_and_attach(state)
    ps = max(p[idx], params.epsilon)

    # Reward
    r = 1.0 if req.outcome == "win" else (0.0 if req.outcome == "loss" else params.draw_value)
    rhat = r / ps

    # Update L with forgetting
    for i, strat in enumerate(state.strategies):
        strat.L = (1.0 - params.lambda_) * strat.L + (params.eta * rhat if i == idx else 0.0)

    # Update counters
    s = state.strategies[idx]
    s.plays += 1
    if req.outcome == "win":
        s.wins += 1
    elif req.outcome == "loss":
        s.losses += 1
    else:
        s.draws += 1

    # Clear pending
    state.pending = None
    _save_state(state)
    # Return updated with fresh p
    state = _load_state()
    p2 = recalc_p_and_attach(state)
    out_strats = []
    for i, st in enumerate(state.strategies):
        out_strats.append({
            "id": st.id, "name": st.name, "L": st.L,
            "p": p2[i] if i < len(p2) else 0.0,
            "plays": st.plays, "wins": st.wins, "losses": st.losses, "draws": st.draws
        })
    return {"strategies": out_strats, "params": state.params}

@app.post("/params", response_model=Params)
def set_params(p: ParamsIn):
    state = _load_state()
    # Clamp ranges
    gamma = min(max(p.gamma, 0.0), 0.9)
    eta = min(max(p.eta, 0.0), 5.0)
    lam = min(max(p.lambda_, 0.0), 0.5)
    drawv = min(max(p.draw_value, 0.0), 1.0)
    state.params.gamma = gamma
    state.params.eta = eta
    state.params.lambda_ = lam
    state.params.draw_value = drawv
    _save_state(state)
    return state.params

@app.post("/strategies", response_model=StateOut)
def strategies(mut: StrategyMutation):
    state = _load_state()
    act = mut.action
    payload = mut.payload or {}

    if act == "add":
        name = payload.get("name", "").strip() or f"Deck {len(state.strategies)+1}"
        new_id = (max([s.id for s in state.strategies]) + 1) if state.strategies else 0
        state.strategies.append(Strategy(id=new_id, name=name))
    elif act == "rename":
        sid = int(payload.get("id"))
        name = payload.get("name", "").strip()
        if not name:
            raise HTTPException(400, "Name cannot be empty.")
        idx = _find_index_by_id(state, sid)
        if idx < 0:
            raise HTTPException(404, "Strategy not found.")
        state.strategies[idx].name = name
    elif act == "delete":
        sid = int(payload.get("id"))
        idx = _find_index_by_id(state, sid)
        if idx < 0:
            raise HTTPException(404, "Strategy not found.")
        if len(state.strategies) <= 2:
            raise HTTPException(400, "Must keep at least two strategies.")
        del state.strategies[idx]
        state.pending = None
    elif act == "reset_weights":
        for s in state.strategies:
            s.L = 0.0
            s.plays = s.wins = s.losses = s.draws = 0
        state.pending = None
    else:
        raise HTTPException(400, "Unknown action.")

    _save_state(state)
    # Return updated
    state = _load_state()
    p = recalc_p_and_attach(state)
    out_strats = []
    for i, st in enumerate(state.strategies):
        out_strats.append({
            "id": st.id, "name": st.name, "L": st.L,
            "p": p[i] if i < len(p) else 0.0,
            "plays": st.plays, "wins": st.wins, "losses": st.losses, "draws": st.draws
        })
    return {"strategies": out_strats, "params": state.params}

@app.post("/import", response_model=StateOut)
def import_state(data: Dict):
    try:
        # Basic validation through model
        incoming = State(**data)
    except Exception as e:
        raise HTTPException(400, f"Invalid state JSON: {e}")

    _save_state(incoming)
    # Return normalized/aliased
    st = _load_state()
    p = recalc_p_and_attach(st)
    out_strats = []
    for i, s in enumerate(st.strategies):
        out_strats.append({
            "id": s.id, "name": s.name, "L": s.L,
            "p": p[i] if i < len(p) else 0.0,
            "plays": s.plays, "wins": s.wins, "losses": s.losses, "draws": s.draws
        })
    return {"strategies": out_strats, "params": st.params}

@app.get("/export")
def export_state():
    st = _load_state()
    return json.loads(st.model_dump_json(by_alias=True, exclude_none=True))

@app.get("/health")
def health():
    return {"ok": True}