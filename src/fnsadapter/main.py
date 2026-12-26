import typer
import uvicorn

from fnsadapter.api.app import create_app
from fnsadapter.core.config import get_settings
from fnsadapter.core.logging import configure_logging
from fnsadapter.database.protocol import get_database

app = typer.Typer(name="fnsadapter", help="FNS adapter service")


@app.command()
def serve() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    uvicorn.run(
        create_app,
        factory=True,
        host="0.0.0.0",
        port=8000,
        workers=1,  # при необходимости масштабируемся контейнерами
    )


@app.command()
def bootstrap() -> None:
    get_database().bootstrap()


@app.command()
def migrate() -> None:
    get_database().migrate()


if __name__ == "__main__":
    app()
