import base64
from logging import getLogger

from blu._dependencies import client_dependencies
from blu._mPickle import mpickle as pickle
from blu._settings import settings
from blu._nodes import Jsonable, Node
from blu._ssr import escape, is_html_root, render_node_to_html
from blu._utils import json

log = getLogger("blu")


async def render_to_str(root: Node) -> str:
    """
    Render the given `ReactElement` to a `str`.

    :param root: The `ReactElement` to render.

    :returns: An html page as a `str`, with `root` rendered to HTML on
        the server, as well as the bootstrapping code to hydrate the
        page on the client.

    If server-side rendering fails, the page is sent without any
    server-rendered content and is rendered entirely on the client.
    """
    pickled_root = _get_react_data(root)
    try:
        return await _render_page(root, pickled_root, hydrate=True)
    except Exception:
        log.exception(
            "Server-side rendering failed; falling back to client-side rendering."
        )
        return await _render_page(None, pickled_root, hydrate=False)


async def _render_page(root: Node, pickled_root: str, hydrate: bool) -> str:
    scripts = await _get_scripts(pickled_root, hydrate)
    if is_html_root(root):
        content = render_node_to_html(root, head_injection=scripts)
    else:
        body = render_node_to_html(root)
        content = f"<html><head>{scripts}</head><body>{body}</body></html>"
    return "<!DOCTYPE html>" + content


async def _get_scripts(pickled_root: str, hydrate: bool) -> str:
    return "".join(
        [
            await _get_import_map_script(),
            await _get_config_script(hydrate),
            f'<script type="react-data">{pickled_root}</script>',
            _get_bootstrap_script(),
        ]
    )


async def _json_for_script(data: Jsonable) -> str:
    # Keep the JSON from closing the <script> element early.
    return (await json.dumps(data)).replace("<", "\\u003c")


async def _get_import_map_script() -> str:
    import_map = client_dependencies(settings()).import_map
    data = await _json_for_script({"imports": import_map})
    return f'<script type="importmap">{data}</script>'


def _get_bootstrap_script() -> str:
    interpreter = settings().INTERPRETER
    assert interpreter in ["micropython", "pyodide"]
    if interpreter == "micropython":
        bootstrap_script_name = "micropython-bootstrap.js"
    else:
        bootstrap_script_name = "pyodide-bootstrap.js"
    src = escape(f"/_blu_internal/static/{bootstrap_script_name}")
    return f'<script type="module" src="{src}"></script>'


def _get_react_data(root: Node) -> str:
    pickled = pickle.dumps(root)  # type: ignore
    return base64.b64encode(pickled).decode("ascii")


async def _get_config_script(hydrate: bool) -> str:
    data = await _json_for_script(_get_config(hydrate))
    return f'<script type="json" id="config">{data}</script>'


def _get_config(hydrate: bool) -> dict[str, Jsonable]:
    dependencies = client_dependencies(settings())
    return {
        "packages": dependencies.packages,
        "micropythonIndexURL": dependencies.micropython_index_url,
        "pyodideIndexURL": dependencies.pyodide_index_url,
        "pypiIndexURL": dependencies.pypi_index_url,
        "hydrate": hydrate,
    }
