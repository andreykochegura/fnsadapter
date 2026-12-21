import typer
import uvicorn

from fnsadapter.core.config import get_settings
from fnsadapter.database.protocol import get_database

app = typer.Typer(name="fnsadapter", help="FNS adapter service")


@app.command()
def serve() -> None:
    get_settings()  # Validate configuration before starting the server.
    uvicorn.run("fnsadapter.api.app:create_app", factory=True, host="0.0.0.0", port=8000, workers=1)


@app.command()
def bootstrap() -> None:
    get_database().bootstrap()


@app.command()
def migrate() -> None:
    get_database().migrate()


if __name__ == "__main__":
    app()
