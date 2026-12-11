import uvicorn
from alembic import command
from alembic.config import Config

from app.config import ROOT


def main() -> None:
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, access_log=False)


if __name__ == "__main__":
    main()
