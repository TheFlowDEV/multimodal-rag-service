import structlog
from litestar import Litestar, Request, Response, get
from litestar.di import Provide
from litestar.middleware import DefineMiddleware
from litestar.openapi.config import OpenAPIConfig
from litestar.openapi.spec import Components, SecurityScheme

from src.api.dependencies.clients import (
    provide_llm,
    provide_ml,
    provide_qdrant,
    provide_s3,
    provide_temporal,
)
from src.api.lifespan import infra_lifespan
from src.api.middlewares.auth import JWTAuthenticationMiddleware
from src.api.routers import AuthController, ChatController, FileController
from src.exceptions import AppError
from src.logger import get_litestar_logging_config, setup_logging

setup_logging()
logger = structlog.get_logger(__name__)


@get("/")
async def index(request: Request) -> str:
    return "Multimodal RAG app is ready"


def app_error_handler(request: Request, exc: AppError) -> Response:
    status_code = getattr(exc, "status_code", 500)
    return Response(
        content={"detail": str(exc), "status_code": status_code},
        status_code=status_code,
    )


openapi_config = OpenAPIConfig(
    title="Multimodal RAG API",
    version="0.1.0",
    components=Components(
        security_schemes={
            "BearerAuth": SecurityScheme(
                type="http",
                scheme="bearer",
                bearer_format="JWT",
            )
        }
    ),
    security=[{"BearerAuth": []}],
)

app = Litestar(
    route_handlers=[index, AuthController, ChatController, FileController],
    middleware=[
        DefineMiddleware(
            JWTAuthenticationMiddleware, exclude=["^/$", "^/api/v1/auth", "^/schema"]
        )
    ],
    openapi_config=openapi_config,
    logging_config=get_litestar_logging_config(),
    exception_handlers={AppError: app_error_handler},
    lifespan=[infra_lifespan],
    dependencies={
        "qdrant": Provide(provide_qdrant, sync_to_thread=False),
        "s3": Provide(provide_s3, sync_to_thread=False),
        "temporal": Provide(provide_temporal, sync_to_thread=False),
        "llm": Provide(provide_llm, sync_to_thread=False),
        "ml": Provide(provide_ml, sync_to_thread=False),
    },
)
