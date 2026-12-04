import hashlib
from io import BytesIO
import json
from zipfile import ZipFile

from bs4 import BeautifulSoup
import pytest
from pytest_httpserver import HTTPServer

from blu import _dependencies
from blu._dependencies import (
    DependencyDownloadError,
    _files,  # type: ignore
    _key,  # type: ignore
    _mirror_js_graph,  # type: ignore
    _mirror_micropython_packages,  # type: ignore
    _mirror_pyodide,  # type: ignore
    local_url,
)

from tests.utils import asgi_get


def _stored(url_or_key: str) -> bytes:
    key = _key(url_or_key) if "://" in url_or_key else url_or_key
    return _files[key].path.read_bytes()


async def _import_map(path: str) -> dict[str, str]:
    sender = await asgi_get(path)
    soup = BeautifulSoup(sender.body(), "html.parser")
    script = soup.find("script", type="importmap")
    assert script is not None
    return json.loads(script.text)["imports"]


async def _config(path: str) -> dict[str, object]:
    sender = await asgi_get(path)
    soup = BeautifulSoup(sender.body(), "html.parser")
    script = soup.find("script", id="config")
    assert script is not None
    return json.loads(script.text)


async def test_self_hosted_page_loads_dependencies_from_app_server(patch_app):  # type: ignore
    """
    With the default DEPENDENCY_SOURCE ('self-hosted'), rendered pages
    load client-side dependencies from the app server.
    """
    patch_app("basic")
    import_map = await _import_map("/")
    assert set(import_map) >= {"react", "react-dom/client"}
    for url in import_map.values():
        assert url.startswith("/_blu_internal/deps/")
    config = await _config("/")
    assert str(config["micropythonIndexURL"]).startswith("/_blu_internal/deps/")


async def test_cdn_page_loads_dependencies_from_cdns(patch_app):  # type: ignore
    """
    With DEPENDENCY_SOURCE = 'cdn', rendered pages load client-side
    dependencies from CDNs.
    """
    patch_app("dependency_source_cdn")
    import_map = await _import_map("/")
    assert import_map["react"] == "https://esm.sh/react"
    for url in import_map.values():
        assert url.startswith("https://")
    config = await _config("/")
    assert config["micropythonIndexURL"] == "https://micropython.org/pi/v2"
    assert config["pypiIndexURL"] is None


async def test_cdn_page_pyodide(patch_app):  # type: ignore
    patch_app("dependency_source_cdn", "pyodide")
    import_map = await _import_map("/")
    assert import_map["pyodide"].startswith("https://cdn.jsdelivr.net/pyodide/")


async def test_invalid_dependency_source(patch_app):  # type: ignore
    """An unknown DEPENDENCY_SOURCE is rejected."""
    patch_app("dependency_source_invalid")
    with pytest.raises(ValueError, match="DEPENDENCY_SOURCE"):
        await asgi_get("/")


async def test_mirror_js_graph_rewrites_imports(httpserver: HTTPServer):
    """
    Mirroring a JavaScript module mirrors every module it references
    and rewrites those references to point at the app server.
    """
    js = "text/javascript"
    httpserver.expect_request("/entry").respond_with_data(
        'export * from "/dep@1/dep.mjs";\n'
        'import "/scheduler@^1.0.0?target=es2022";\n'
        'const lazy = () => import("./lazy.js");\n'
        'const base = new URL("/assets/base.js", import.meta.url).href;\n'
        'import { other } from "bare-specifier";\n',
        content_type=js,
    )
    httpserver.expect_request("/dep@1/dep.mjs").respond_with_data(
        'import*as a from"./util.mjs";export const x=1;', content_type=js
    )
    httpserver.expect_request("/dep@1/util.mjs").respond_with_data(
        'import*as a from"./dep.mjs";', content_type=js
    )
    httpserver.expect_request(
        "/scheduler@^1.0.0", query_string="target=es2022"
    ).respond_with_data("export default 1;", content_type=js)
    httpserver.expect_request("/lazy.js").respond_with_data(
        "export default 2;", content_type=js
    )
    httpserver.expect_request("/assets/base.js").respond_with_data(
        "export default 3;", content_type=js
    )
    httpserver.expect_request("/assets/data.wasm").respond_with_data(
        b"\0asm", content_type="application/wasm"
    )

    await _mirror_js_graph(
        [httpserver.url_for("/entry"), httpserver.url_for("/assets/data.wasm")]
    )

    httpserver.check_assertions()
    entry = _stored(httpserver.url_for("/entry")).decode()
    assert f'from "{local_url(httpserver.url_for("/dep@1/dep.mjs"))}"' in entry
    scheduler_url = httpserver.url_for("/scheduler@^1.0.0") + "?target=es2022"
    assert f'import "{local_url(scheduler_url)}"' in entry
    assert "%3Ftarget=es2022" in local_url(scheduler_url)
    assert f'import("{local_url(httpserver.url_for("/lazy.js"))}")' in entry
    assert f'new URL("{local_url(httpserver.url_for("/assets/base.js"))}"' in entry
    assert 'from "bare-specifier"' in entry
    assert _stored(httpserver.url_for("/dep@1/util.mjs")).startswith(
        b"import*as a from"
    )
    assert _stored(scheduler_url) == b"export default 1;"
    assert _stored(httpserver.url_for("/assets/data.wasm")) == b"\0asm"


async def test_mirror_js_graph_download_failure(httpserver: HTTPServer):
    httpserver.expect_request("/entry").respond_with_data("nope", status=404)
    with pytest.raises(DependencyDownloadError, match="/entry"):
        await _mirror_js_graph([httpserver.url_for("/entry")])


async def test_mirror_micropython_packages(
    httpserver: HTTPServer,
    monkeypatch: pytest.MonkeyPatch,
):
    """
    MicroPython packages are mirrored, and the mirrored index only lists
    the mirrored versions of version-constrained packages.
    """
    root = httpserver.url_for("/pi/v2")
    monkeypatch.setattr(_dependencies, "MICROPYTHON_INDEX_URL", root)
    httpserver.expect_request("/pi/v2/index.json").respond_with_json(
        {
            "v": 2,
            "packages": [
                {"name": "abc", "versions": {"py": ["0.0.1", "0.1.0"]}},
                {"name": "fnmatch", "versions": {"py": ["0.5.0", "0.6.0", "0.6.1"]}},
                {"name": "other", "versions": {"py": ["1.0"]}},
            ],
        }
    )
    for name, version, file_hash in [
        ("abc", "0.0.1", "aa11"),
        ("fnmatch", "0.6.1", "bb22"),
        ("logging", "latest", "cc33"),
    ]:
        httpserver.expect_request(
            f"/pi/v2/package/py/{name}/{version}.json"
        ).respond_with_json({"hashes": [[f"{name}.py", file_hash]]})
        httpserver.expect_request(
            f"/pi/v2/file/{file_hash[:2]}/{file_hash}"
        ).respond_with_data(f"# {name}")

    await _mirror_micropython_packages(["abc==0.0.1", "fnmatch~=0.6.0", "logging"])

    httpserver.check_assertions()
    index = json.loads(_stored(f"{root}/index.json"))
    assert index["packages"] == [
        {"name": "abc", "versions": {"py": ["0.0.1"]}},
        {"name": "fnmatch", "versions": {"py": ["0.6.1"]}},
    ]
    assert _stored(f"{root}/file/bb/bb22") == b"# fnmatch"
    assert _stored(f"{root}/file/cc/cc33") == b"# logging"
    assert json.loads(_stored(f"{root}/package/py/logging/latest.json"))


def _wheel(name: str, version: str, requires: list[str]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as wheel:
        metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"
        metadata += "".join(f"Requires-Dist: {r}\n" for r in requires)
        wheel.writestr(f"{name}-{version}.dist-info/METADATA", metadata)
    return buffer.getvalue()


async def test_mirror_pyodide(httpserver: HTTPServer, monkeypatch: pytest.MonkeyPatch):
    """
    Pyodide requirements are resolved like micropip resolves them:
    pyodide-lock.json packages are used when their version matches, and
    otherwise the newest compatible wheel from PyPI is used. Everything
    needed is mirrored, and PyPI wheels are listed in a mirrored index.
    """
    index_url = httpserver.url_for("/pyodide/full/")
    simple_url = httpserver.url_for("/simple/")
    monkeypatch.setattr(_dependencies, "PYODIDE_INDEX_URL", index_url)
    monkeypatch.setattr(_dependencies, "_PYPI_SIMPLE_URL", simple_url)
    lock = {
        "info": {
            "abi_version": "2026_0",
            "arch": "wasm32",
            "platform": "emscripten_5_0_3",
            "python": "3.14.2",
        },
        "packages": {
            "micropip": {
                "version": "0.11.1",
                "file_name": "micropip.whl",
                "depends": [],
            },
            "dep": {"version": "1.5", "file_name": "dep.whl", "depends": ["shared"]},
            "shared": {"version": "1.0", "file_name": "shared.whl", "depends": []},
            "pinned": {"version": "2.0", "file_name": "pinned-lock.whl", "depends": []},
            "unused": {"version": "1.0", "file_name": "unused.whl", "depends": []},
        },
    }
    for name in [
        "pyodide.js",
        "pyodide.asm.mjs",
        "pyodide.asm.wasm",
        "python_stdlib.zip",
    ]:
        httpserver.expect_request(f"/pyodide/full/{name}").respond_with_data(name)
    httpserver.expect_request("/pyodide/full/pyodide-lock.json").respond_with_json(lock)
    for file_name in ["micropip.whl", "dep.whl", "shared.whl"]:
        httpserver.expect_request(f"/pyodide/full/{file_name}").respond_with_data(
            file_name
        )

    wheels = {
        "pkg-1.0-py3-none-any.whl": _wheel(
            "pkg",
            "1.0",
            [
                "dep>=1",
                "extra-only; extra == 'x'",
                "windows-only; sys_platform == 'win32'",
                "Pinned==1.0",
            ],
        ),
        "pinned-1.0-py3-none-any.whl": _wheel("pinned", "1.0", []),
    }
    for filename, content in wheels.items():
        httpserver.expect_request(f"/files/{filename}").respond_with_data(content)

    def simple_file(filename: str) -> dict[str, object]:
        content = wheels.get(filename, b"")
        return {
            "filename": filename,
            "url": httpserver.url_for(f"/files/{filename}"),
            "hashes": {"sha256": hashlib.sha256(content).hexdigest()},
        }

    httpserver.expect_request("/simple/pkg/").respond_with_json(
        {
            "name": "pkg",
            "versions": ["1.0", "2.0"],
            "files": [
                simple_file("pkg-1.0-py3-none-any.whl"),
                simple_file("pkg-2.0-cp314-cp314-win_amd64.whl"),
            ],
        }
    )
    httpserver.expect_request("/simple/pinned/").respond_with_json(
        {
            "name": "pinned",
            "versions": ["1.0"],
            "files": [simple_file("pinned-1.0-py3-none-any.whl")],
        }
    )

    await _mirror_pyodide(["pkg"])

    httpserver.check_assertions()
    for file_name in ["micropip.whl", "dep.whl", "shared.whl"]:
        assert _stored(index_url + file_name) == file_name.encode()
    assert _key(index_url + "unused.whl") not in _files
    pkg_url = httpserver.url_for("/files/pkg-1.0-py3-none-any.whl")
    pkg_page = _stored("pypi-index/pkg/").decode()
    assert local_url(pkg_url) in pkg_page
    sha = hashlib.sha256(wheels["pkg-1.0-py3-none-any.whl"]).hexdigest()
    assert f"#sha256={sha}" in pkg_page
    assert "pinned-1.0-py3-none-any.whl" in _stored("pypi-index/pinned/").decode()
    assert "pypi-index/dep/" not in _files
