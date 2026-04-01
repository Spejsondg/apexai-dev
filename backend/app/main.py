"""ApexAI Dev - Main FastAPI server.

Entry point for the AI backend. Provides:
- REST API for task management and project operations
- WebSocket endpoint for real-time communication with VS Code
- Project indexing and memory system management
"""

import logging
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.agents.workflow import WorkflowManager
from app.config import settings
from app.memory.graph_store import GraphStore
from app.memory.session_store import SessionStore
from app.memory.vector_store import VectorStore
from app.models.schemas import (
    AgentMessage,
    ChatMessage,
    DebugEvent,
    DiagnosticReport,
    DiffResponse,
    ProjectInfo,
)
from app.services.sandbox import SandboxManager
from app.utils.indexer import ProjectIndexer

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger(__name__)

# --- Shared state ---
graph_store = GraphStore()
vector_store = VectorStore()
session_store = SessionStore()
sandbox = SandboxManager()
workflow_manager: WorkflowManager | None = None
indexer: ProjectIndexer | None = None

# Connected VS Code clients
connected_clients: dict[str, WebSocket] = {}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan - startup and shutdown."""
    global workflow_manager, indexer

    logger.info("ApexAI Dev starting up...")

    # Connect to memory systems (graceful degradation)
    await graph_store.connect()
    await vector_store.connect()
    await session_store.connect()
    sandbox.connect()

    # Initialize workflow manager
    workflow_manager = WorkflowManager(graph_store, vector_store, sandbox)
    indexer = ProjectIndexer(graph_store, vector_store)

    logger.info("ApexAI Dev ready!")
    logger.info("  Neo4j: %s", "connected" if graph_store.is_connected else "offline")
    logger.info("  ChromaDB: %s", "connected" if vector_store.is_connected else "in-memory")
    logger.info("  Redis: %s", "connected" if session_store.is_connected else "in-memory")
    logger.info("  Docker: %s", "available" if sandbox.is_available else "offline")

    yield

    # Shutdown
    logger.info("ApexAI Dev shutting down...")
    await graph_store.disconnect()
    await session_store.disconnect()


app = FastAPI(
    title="ApexAI Dev",
    description="Autonomous Multi-Agent AI Development Assistant for ApexOS",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# REST API Endpoints
# =============================================================================


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy", "version": "0.1.0"}


@app.get("/status")
async def system_status() -> dict[str, object]:
    """Get detailed system status."""
    graph_stats = await graph_store.get_stats() if graph_store.is_connected else {}
    vector_stats = await vector_store.get_stats() if vector_store.is_connected else {}

    return {
        "services": {
            "neo4j": graph_store.is_connected,
            "chromadb": vector_store.is_connected,
            "redis": session_store.is_connected,
            "docker": sandbox.is_available,
        },
        "graph_stats": graph_stats,
        "vector_stats": vector_stats,
        "connected_clients": len(connected_clients),
    }


@app.post("/api/chat", response_model=dict)
async def chat(message: ChatMessage) -> dict[str, object]:
    """Process a chat message from VS Code.

    This is the main entry point for user commands. It triggers
    the full multi-agent workflow.
    """
    if not workflow_manager:
        return {"error": "System not initialized"}

    session_id = message.session_id or str(uuid.uuid4())

    # Save message to session
    await session_store.add_message(session_id, "user", message.content)

    # Execute the multi-agent workflow
    result = await workflow_manager.execute(
        user_request=message.content,
        session_id=session_id,
    )

    # Save result to session
    await session_store.save_session(
        session_id,
        {
            "task_id": result.task_id,
            "status": result.status.value,
            "messages": result.messages,
        },
    )

    # Notify connected clients
    for client_id, ws in connected_clients.items():
        try:
            await ws.send_json(
                AgentMessage(
                    agent=result.current_agent,
                    message_type="completion" if result.status.value == "completed" else "status",
                    content=result.messages[-1] if result.messages else "",
                    data={
                        "task_id": result.task_id,
                        "status": result.status.value,
                        "diffs": [d.model_dump() for d in result.generated_diffs],
                        "build_result": (
                            result.build_result.model_dump()
                            if result.build_result
                            else None
                        ),
                    },
                ).model_dump()
            )
        except Exception as e:
            logger.warning("Failed to notify client %s: %s", client_id, e)

    return {
        "session_id": session_id,
        "task_id": result.task_id,
        "status": result.status.value,
        "messages": result.messages,
        "diffs": [d.model_dump() for d in result.generated_diffs],
        "build_result": result.build_result.model_dump() if result.build_result else None,
    }


@app.post("/api/diff/response")
async def handle_diff_response(response: DiffResponse) -> dict[str, str]:
    """Handle user's response to a proposed diff (accept/reject/comment)."""
    logger.info(
        "Diff response: %s -> %s (comment: %s)",
        response.diff_id,
        response.action.value,
        response.comment,
    )

    # In production, this would:
    # - Apply accepted diffs to the working directory
    # - Trigger git staging and commit
    # - Send comments back to the Coder agent for revision

    return {
        "status": "processed",
        "diff_id": response.diff_id,
        "action": response.action.value,
    }


@app.post("/api/diagnostics")
async def receive_diagnostics(report: DiagnosticReport) -> dict[str, str]:
    """Receive LSP diagnostics from VS Code.

    The extension sends real-time error/warning information
    so the AI can proactively suggest fixes.
    """
    logger.info(
        "Received %d diagnostics for %s",
        len(report.diagnostics),
        report.file_path,
    )

    # Store diagnostics for proactive analysis
    # In production, this could trigger automatic fix suggestions

    return {"status": "received", "count": str(len(report.diagnostics))}


@app.post("/api/debug/event")
async def receive_debug_event(event: DebugEvent) -> dict[str, str]:
    """Receive debug events from VS Code DAP integration.

    When an exception occurs during debugging, the extension
    sends the full context so the AI can analyze it immediately.
    """
    logger.info(
        "Debug event: %s at %s:%d - %s",
        event.event_type,
        event.file_path,
        event.line,
        event.exception_message,
    )

    # In production, this would trigger automatic analysis
    # and suggest fixes before the user even asks

    return {"status": "received", "event_type": event.event_type}


@app.post("/api/project/index")
async def index_project(project_root: str = "") -> ProjectInfo:
    """Index a C# project for analysis.

    Parses all .cs files and stores structure in Neo4j + ChromaDB.
    """
    if not indexer:
        raise RuntimeError("Indexer not initialized")

    root = project_root or settings.project_root
    if not root:
        raise ValueError("Project root not specified")

    return await indexer.index_project(root)


@app.get("/api/project/info")
async def project_info() -> dict[str, object]:
    """Get current project information."""
    graph_stats = await graph_store.get_stats() if graph_store.is_connected else {}
    vector_stats = await vector_store.get_stats() if vector_store.is_connected else {}

    return {
        "project_name": settings.project_name,
        "project_root": settings.project_root,
        "graph_stats": graph_stats,
        "vector_stats": vector_stats,
    }


@app.get("/api/sessions/{session_id}/messages")
async def get_session_messages(session_id: str) -> dict[str, object]:
    """Get conversation history for a session."""
    messages = await session_store.get_messages(session_id)
    return {"session_id": session_id, "messages": messages}


# =============================================================================
# WebSocket Endpoint
# =============================================================================


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time VS Code communication.

    Handles:
    - Live status updates from agents
    - Real-time diff previews
    - Build output streaming
    - Diagnostic notifications
    """
    await websocket.accept()
    client_id = str(uuid.uuid4())[:8]
    connected_clients[client_id] = websocket
    logger.info("Client connected: %s", client_id)

    try:
        while True:
            data = await websocket.receive_json()
            message_type = data.get("type", "")

            if message_type == "chat":
                # Process chat message through workflow
                chat_msg = ChatMessage(
                    content=data.get("content", ""),
                    context=data.get("context", {}),
                    session_id=data.get("session_id", ""),
                )
                # Run asynchronously and stream updates
                await websocket.send_json({
                    "type": "status",
                    "message": "Przetwarzanie żądania...",
                    "agent": "system",
                })

                if workflow_manager:
                    result = await workflow_manager.execute(
                        user_request=chat_msg.content,
                        session_id=chat_msg.session_id,
                    )
                    await websocket.send_json({
                        "type": "result",
                        "task_id": result.task_id,
                        "status": result.status.value,
                        "messages": result.messages,
                        "diffs": [d.model_dump() for d in result.generated_diffs],
                    })

            elif message_type == "diagnostic":
                # Store incoming diagnostics
                await websocket.send_json({
                    "type": "ack",
                    "message": "Diagnostics received",
                })

            elif message_type == "debug_event":
                # Process debug event
                await websocket.send_json({
                    "type": "ack",
                    "message": "Debug event received",
                })

            elif message_type == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        logger.info("Client disconnected: %s", client_id)
    finally:
        connected_clients.pop(client_id, None)
