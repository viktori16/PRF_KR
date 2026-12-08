"""FastAPI-приложение курсовой работы, использующее общий AppService и SQLite."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..app.service import AppService, UserError
from ..db import Database, NotFoundError, Repository, default_db_path
from ..db.seed import seed_if_empty


class CalculateRequest(BaseModel):
    function_id: int = Field(gt=0)
    args: list[int] = Field(default_factory=list, max_length=20)
    model: str = "ПРФ"


class CalculateResponse(BaseModel):
    function: str
    model: str
    args: list[int]
    result: int
    steps: int
    seconds: float
    execution_time: float


class FunctionResponse(BaseModel):
    id: int
    name: str
    description: str
    arity: int
    tags: list[str]
    models: list[str]


BASE_DIR = Path(__file__).resolve().parent


def create_app(db_path: str | None = None) -> FastAPI:
    """Фабрика приложения; db_path удобен для изолированных тестов."""
    path = db_path or default_db_path()
    database = Database(path)
    repository = Repository(database)
    seed_if_empty(repository)
    service = AppService(repository)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        database.close()

    app = FastAPI(
        title="Курсовая — API",
        description="Вычисление примитивно рекурсивных функций и работа с историей.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.service = service
    app.state.repository = repository

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(BASE_DIR / "templates" / "index.html")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "database": "connected"}

    @app.get("/api/functions", response_model=list[FunctionResponse])
    def functions(
        search: Annotated[str | None, Query(max_length=100)] = None,
        tag: Annotated[str | None, Query(max_length=40)] = None,
    ):
        result = []
        for item in service.functions(tag=tag, search=search):
            try:
                arity = item.build().arity
            except (AttributeError, TypeError):
                arity = 0
            result.append(FunctionResponse(
                id=item.id, name=item.name, description=item.description,
                arity=arity, tags=item.tags, models=service.models_for(item),
            ))
        return result

    @app.get("/api/tags")
    def tags():
        return [{"name": name, "count": count} for name, count in service.tags()]

    @app.post("/api/calculate", response_model=CalculateResponse)
    def calculate(payload: CalculateRequest):
        if any(value < 0 for value in payload.args):
            raise HTTPException(status_code=422, detail="Аргументы должны быть неотрицательными")
        try:
            stored = service.get_function(payload.function_id)
            outcome = service.run(stored, payload.model, tuple(payload.args))
        except UserError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return CalculateResponse(
            function=outcome.function, model=outcome.model,
            args=list(outcome.args), result=outcome.result,
            steps=outcome.steps, seconds=outcome.seconds,
            execution_time=outcome.seconds,
        )

    @app.get("/api/history")
    def history(limit: Annotated[int, Query(ge=1, le=500)] = 100):
        return [
            {
                "id": run.id, "function_name": run.function_name,
                "model": run.model, "args": run.args,
                "result": run.result, "steps": run.steps,
                "seconds": run.seconds, "execution_time": run.seconds,
                "created_at": run.created_at,
            }
            for run in service.history(limit=limit)
        ]

    @app.delete("/api/history/{run_id}")
    def delete_history_item(run_id: int):
        if run_id <= 0:
            raise HTTPException(status_code=422, detail="Некорректный идентификатор")
        try:
            deleted = repository.delete_run(run_id)
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"deleted": deleted, "id": run_id}

    @app.delete("/api/history")
    def clear_history():
        return {"deleted": service.clear_history()}

    return app


app = create_app()
