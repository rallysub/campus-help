import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from secrets import token_hex
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import ROOT, Settings, resolve_jwt_secret
from app.database import make_engine
from app.routers import auth, chat
from app.schemas import ErrorRead, ValidationErrorRead, ValidationIssue
from app.security import hash_password


logger = logging.getLogger("uvicorn.error")
REQUEST_VALIDATION_TEXT = {
    "username": "Логин должен содержать от 3 до 32 символов. Используйте латинские буквы, цифры, точки, дефисы или подчёркивания.",
    "password": "Введите пароль от 8 до 128 символов. Одних пробелов недостаточно.",
    "text": "Введите сообщение длиной от 1 до 1000 символов.",
    "session_id": "Укажите корректный ID диалога.",
}


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.jwt_secret = resolve_jwt_secret(config)
        application.state.token_minutes = config.token_minutes
        application.state.dummy_password_hash = await hash_password(token_hex(32))
        engine = make_engine(config.database_url)
        application.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            yield
        finally:
            await engine.dispose()

    application = FastAPI(
        title="Кампус Помощь API",
        description="Регистрация, вход и персональные диалоги с ботом поддержки учебной платформы.",
        version="1.0.0",
        lifespan=lifespan,
        responses={500: {"model": ErrorRead, "description": "Ошибка сервера"}},
        docs_url=None,
        redoc_url=None,
    )
    application.include_router(auth.router)
    application.include_router(chat.router)
    application.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")

    @application.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(ROOT / "frontend" / "index.html")

    @application.get("/docs", include_in_schema=False)
    async def docs() -> HTMLResponse:
        assets = "/static/vendor/swagger"
        return get_swagger_ui_html(
            openapi_url="/openapi.json",
            title="Кампус Помощь API",
            swagger_js_url=f"{assets}/swagger-ui-bundle.js",
            swagger_css_url=f"{assets}/swagger-ui.css",
            swagger_favicon_url=f"{assets}/favicon-32x32.png",
            swagger_ui_parameters={"validatorUrl": None},
        )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        issues = [
            ValidationIssue(
                field=".".join(str(part) for part in item["loc"][1:]) or "body",
                message=REQUEST_VALIDATION_TEXT.get(item["loc"][-1], "Проверьте формат запроса и обязательные поля."),
            )
            for item in error.errors()
        ]
        return JSONResponse(status_code=422, content=ValidationErrorRead(detail=issues).model_dump())

    @application.middleware("http")
    async def log_request(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Ошибка обработки запроса")
            response = JSONResponse(status_code=500, content={"detail": "Ошибка сервера. Попробуйте позже."})

        if request.url.path.startswith(("/auth/", "/chat/")):
            response.headers["Cache-Control"] = "no-store"

        route = request.scope.get("route")
        path = getattr(route, "path", "/static" if request.url.path.startswith("/static/") else "<unknown>")
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        logger.log(level, "%s %s %s %.1f ms", request.method, path, response.status_code, (perf_counter() - started) * 1000)
        return response

    return application


app = create_app()
