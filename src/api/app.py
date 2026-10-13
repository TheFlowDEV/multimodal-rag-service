import structlog
from litestar import Litestar, Request, Response, get

from src.api.routers import AuthController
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


app = Litestar(
    route_handlers=[index, AuthController],
    logging_config=get_litestar_logging_config(),
    exception_handlers={AppError: app_error_handler},
)
