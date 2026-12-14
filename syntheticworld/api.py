"""Live training and maze turns, advanced only by session actions."""
import os
import secrets
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .lab import Session


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["train", "new_maze", "move", "return_to_training", "scramble", "evaluate_batch",
                  "recover", "recover_train", "recover_test", "recover_move"]
    count: int = Field(default=1, ge=1, le=12)


class StartOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seed: int | None = Field(default=None, ge=0, le=2**32 - 1)


def create_app(static: Path | None = None) -> FastAPI:
    app = FastAPI(title="Common Signal · Robot Protocol Lab")
    sessions: OrderedDict[str, Session] = OrderedDict()
    sessions_lock = Lock()

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/lab", status_code=201)
    def start(options: StartOptions | None = None):
        token = secrets.token_hex(16)
        seed = options.seed if options and options.seed is not None else secrets.randbits(32)
        session = Session(seed)
        with sessions_lock:
            sessions[token] = session
            if len(sessions) > 32:
                sessions.popitem(last=False)
        return {"id": token, **session.summary()}

    @app.post("/api/lab/{token}")
    def advance(token: str, action: Action):
        with sessions_lock:
            session = sessions.get(token)
            if session is None:
                raise HTTPException(404, "This session has expired. Train a new pair.")
            sessions.move_to_end(token)
        with session.lock:
            try:
                if action.kind == "train":
                    session.train(action.count)
                elif action.kind == "new_maze":
                    session.new_maze()
                elif action.kind == "return_to_training":
                    session.return_to_training()
                elif action.kind == "scramble":
                    session.scramble()
                elif action.kind == "evaluate_batch":
                    session.evaluate_batch()
                elif action.kind == "recover":
                    session.begin_recovery()
                elif action.kind in {"recover_train", "recover_test", "recover_move"}:
                    session.recovery_action(action.kind, action.count)
                else:
                    session.move()
            except ValueError as error:
                raise HTTPException(409, str(error)) from error
            return {"id": token, **session.summary()}

    directory = static or Path(os.getenv("SYNTHETICWORLD_STATIC", "frontend/dist"))
    if directory.is_dir():
        @app.get("/lab", include_in_schema=False)
        @app.get("/lab/", include_in_schema=False)
        def lab_page():
            return FileResponse(directory / "index.html")

        app.mount("/", StaticFiles(directory=directory, html=True), name="dashboard")
    return app


app = create_app()
