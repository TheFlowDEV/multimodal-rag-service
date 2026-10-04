import structlog
from litestar import Litestar, Request, get

from src.logger import get_litestar_logging_config, setup_logging

setup_logging()
logger = structlog.get_logger(__name__)


@get("/")
async def index(request: Request) -> str:
    return "Multimodal RAG app is ready"


app = Litestar(
    route_handlers=[index],
    logging_config=get_litestar_logging_config(),
)
