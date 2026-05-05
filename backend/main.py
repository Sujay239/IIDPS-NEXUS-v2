from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from contextlib import asynccontextmanager
from typing import List
import asyncio
import json
import urllib.request
import logging

from ml_engine import ml_model
from network_monitor import traffic_simulator_loop, traffic_stats, recent_alerts

# ──────────────────────────────────────────────
# WebSocket Connection Manager
# ──────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print(f"[WebSocket] Client connected. Total: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            print("[WebSocket] Client disconnected.")

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                # Handle stale connections
                pass

manager = ConnectionManager()

# ──────────────────────────────────────────────
# IIDPS Action Endpoints (Triggered by Vanguard AI)
# ──────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting up IIDPS Backend...")
    print("LLM Core: Google Gemini (via Puter.js) - Cloud-based speed.")
    # Train the ML model on startup using the synthetic dataset
    ml_model.train()
    
    # Start the network monitor task with WebSocket broadcast callback
    sim_task = asyncio.create_task(traffic_simulator_loop(alert_callback=manager.broadcast))
    
    yield
    print("Shutting down IIDPS Backend...")
    sim_task.cancel()

app = FastAPI(title="IIDPS NEXUS API", lifespan=lifespan)

# Allow Frontend to communicate with the Backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"status": "IIDPS Backend is running.", "llm": "Google Gemini (Puter.js Integration)"}

@app.get("/api/status")
@app.get("/api/v1/stats")
def get_status():
    # Map traffic_stats to the format expected by the frontend Dashboard
    return {
        "status": "Active",
        "packets_per_sec": traffic_stats["active_connections"] * 10, # Mocked multiplier for visual effect
        "bytes_per_sec": int(traffic_stats["bandwidth_mbps"] * 1024 * 1024),
        "active_threats": len([a for a in recent_alerts if a["severity"] == "critical"]),
        "total_blocked_ips": traffic_stats["threats_blocked"],
        "threat_level": f"DEFCON {traffic_stats['defcon_level']}"
    }

@app.get("/api/v1/blocklist")
def get_blocklist():
    # Return recent alerts as a blocklist for now
    return list(recent_alerts)

@app.get("/api/dashboard")
def get_dashboard_data():
    return {
        "stats": traffic_stats,
        "recent_alerts": list(recent_alerts)
    }

@app.post("/api/actions/clear-logs")
def clear_logs():
    recent_alerts.clear()
    traffic_stats["defcon_level"] = 5
    return {"status": "success", "message": "Threat logs cleared and DEFCON reset to 5."}

@app.post("/api/actions/simulate-attack")
def simulate_attack():
    from datetime import datetime
    traffic_stats["threats_blocked"] += 1
    recent_alerts.appendleft({
        "id": int(datetime.now().timestamp() * 1000),
        "type": "AI Triggered Attack Simulation",
        "ip": "10.0.0.99",
        "time": datetime.now().strftime("%H:%M:%S"),
        "severity": "critical",
        "confidence": "100.0%"
    })
    traffic_stats["defcon_level"] = max(1, 5 - min(4, len(recent_alerts) // 2))
    return {"status": "success", "message": "Attack simulation initiated by AI."}

# ──────────────────────────────────────────────
# WebSocket Endpoint
# ──────────────────────────────────────────────

@app.websocket("/ws/alerts")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
