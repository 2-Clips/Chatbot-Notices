import os
import json
from typing import Optional
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

import llm


load_dotenv()

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Hansung Chatbot Server")

# Allow browser apps to call the API easily; tighten in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    language: Optional[str] = "한국어"


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/chat")
async def chat(req: ChatRequest):
    session_id = req.session_id or "session-http"
    # Collect streamed chunks into a single string for HTTP usage
    chunks = []
    for chunk in llm.get_ai_response(req.message, language=req.language or "한국어", session_id=session_id):
        chunks.append(chunk)
    return {
        "session_id": session_id,
        "message": req.message,
        "answer": "".join(chunks),
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    logging.info("[WS] Connected")
    try:
        while True:
            data = await websocket.receive_text()
            try:
                payload = json.loads(data)
            except Exception:
                await websocket.send_json({"type": "error", "error": "Invalid JSON payload"})
                continue

            message = payload.get("message")
            if not message:
                await websocket.send_json({"type": "error", "error": "Missing 'message'"})
                continue

            session_id = payload.get("session_id") or f"ws-{id(websocket)}"
            language = payload.get("language") or "한국어"

            logging.info(f"[WS] Received message (len={len(message)}), session_id={session_id}, lang={language}")
            await websocket.send_json({"type": "started", "session_id": session_id})
            try:
                sent = 0
                for chunk in llm.get_ai_response(message, language=language, session_id=session_id):
                    # Stream each chunk to the client
                    await websocket.send_json({"type": "chunk", "text": str(chunk)})
                    sent += 1
                logging.info(f"[WS] Stream done, chunks sent={sent}")
                await websocket.send_json({"type": "done"})
            except Exception as e:
                logging.exception("[WS] Error while streaming response")
                await websocket.send_json({"type": "error", "error": str(e)})

    except WebSocketDisconnect:
        # Client disconnected; exit gracefully
        logging.info("[WS] Disconnected")
        return


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
