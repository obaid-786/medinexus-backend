"""In-process WebSocket connection registry."""
import logging
from typing import Dict, List

from fastapi import WebSocket

logger = logging.getLogger("medicare.ws")


class ConnectionManager:
    def __init__(self) -> None:
        self.employee_connections: List[WebSocket] = []
        self.patient_connections: Dict[int, List[WebSocket]] = {}

    # ---- Employee panel -------------------------------------------------
    async def connect_employee(self, ws: WebSocket) -> None:
        await ws.accept()
        self.employee_connections.append(ws)
        logger.info("Employee connected. Total=%s", len(self.employee_connections))

    def disconnect_employee(self, ws: WebSocket) -> None:
        if ws in self.employee_connections:
            self.employee_connections.remove(ws)

    async def broadcast_employee(self, payload: dict) -> None:
        dead: List[WebSocket] = []
        for ws in list(self.employee_connections):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect_employee(ws)

    # ---- Patient chat ---------------------------------------------------
    async def connect_patient(self, ws: WebSocket, patient_id: int) -> None:
        await ws.accept()
        self.patient_connections.setdefault(patient_id, []).append(ws)

    def disconnect_patient(self, ws: WebSocket, patient_id: int) -> None:
        conns = self.patient_connections.get(patient_id, [])
        if ws in conns:
            conns.remove(ws)
        if not conns:
            self.patient_connections.pop(patient_id, None)


manager = ConnectionManager()