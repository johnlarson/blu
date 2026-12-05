import asyncio
import os
import subprocess
from tempfile import mkdtemp

from blu._dependencies import CACHE_DIR_ENV_VAR
from blu._utils import get_available_port


def cli():
    _run_server()


def _run_server():
    # Every server process that uvicorn starts on reload shares this
    # directory, so client-side dependencies are downloaded only once.
    env = {**os.environ}
    env.setdefault(CACHE_DIR_ENV_VAR, mkdtemp(prefix="blu-deps-"))
    proc = subprocess.Popen(
        [
            "uvicorn",
            "--port",
            str(get_available_port()),
            "--reload",
            "blu:app",
        ],
        env=env,
    )
    return proc


def cli_other():
    asyncio.run(_run_server())
