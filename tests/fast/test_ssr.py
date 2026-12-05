import json
import math

from bs4 import BeautifulSoup
import pytest

from blu import Key, WrongEnvironmentError, client, use_effect, use_ref, use_state
from blu.html import (
    body,
    br,
    button,
    div,
    head,
    html,
    input,
    option,
    p,
    pre,
    script,
    select,
    span,
    textarea,
    title,
)
from blu._ssr import js_number_to_string, render_node_to_html

from tests.utils import asgi_get


@pytest.mark.parametrize(
    ("node", "expected"),
    [
        (None, ""),
        ("Hello", "Hello"),
        (1, "1"),
        (2.5, "2.5"),
        (True, "True"),
        ("<a & 'b'>", "&lt;a &amp; &#x27;b&#x27;&gt;"),
        (("A", "B"), "A<!-- -->B"),
        (["A", None, "", "B"], "A<!-- -->B"),
        (Key(1)["A", "B"], "A<!-- -->B"),
        (div["A", span["B"], "C"], "<div>A<span>B</span>C</div>"),
        (div["A", ("B", ["C"])], "<div>A<!-- -->B<!-- -->C</div>"),
        (br, "<br/>"),
        (input(type="text", disabled=True), '<input type="text" disabled=""/>'),
    ],
)
def test_render_nodes(node, expected):
    """Nodes render to the markup React DOM's server renderer produces."""
    assert render_node_to_html(node) == expected


@pytest.mark.parametrize(
    ("props", "expected"),
    [
        ({"className": "a b"}, ' class="a b"'),
        ({"htmlFor": "x"}, ' for="x"'),
        ({"id": 'a"b'}, ' id="a&quot;b"'),
        ({"tabIndex": 1.0}, ' tabIndex="1"'),
        ({"hidden": True}, ' hidden=""'),
        ({"hidden": False}, ""),
        ({"title": None}, ""),
        ({"data-x": True}, ' data-x="true"'),
        ({"aria-hidden": False}, ' aria-hidden="false"'),
        ({"draggable": True}, ' draggable="true"'),
        ({"title": True}, ""),
        ({"download": True}, ' download=""'),
        ({"download": "f.txt"}, ' download="f.txt"'),
        (
            {"style": {"backgroundColor": "red", "marginTop": 4, "opacity": 0.5}},
            ' style="background-color:red;margin-top:4px;opacity:0.5"',
        ),
        (
            {"style": {"--my-var": 3, "msTransform": "none"}},
            ' style="--my-var:3;-ms-transform:none"',
        ),
        ({"style": {"color": None}}, ""),
        ({"key": 1, "ref": object(), "suppressHydrationWarning": True}, ""),
        ({"bad name": "x"}, ""),
    ],
)
def test_render_attributes(props, expected):
    """Props render to attributes the way React DOM renders them."""
    assert render_node_to_html(div(props)) == f"<div{expected}></div>"


def test_dangerously_set_inner_html():
    node = div(dangerouslySetInnerHTML={"__html": "<b>raw</b>"})["ignored"]
    assert render_node_to_html(node) == "<div><b>raw</b></div>"


def test_form_elements():
    assert (
        render_node_to_html(input(defaultValue="x", defaultChecked=True))
        == '<input value="x" checked=""/>'
    )
    assert render_node_to_html(textarea(defaultValue="hi")) == "<textarea>hi</textarea>"
    assert (
        render_node_to_html(select(value="b")[option(value="a")["A"], option["b"]])
        == '<select><option value="a">A</option><option selected="">b</option></select>'
    )


def test_leading_newline_preserved():
    assert render_node_to_html(pre["\nx"]) == "<pre>\n\nx</pre>"


def test_script_content_cannot_close_element():
    rendered = render_node_to_html(script["a</script><b>"])
    assert rendered == "<script>a<\\/script><b></script>"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (3.0, "3"),
        (-0.5, "-0.5"),
        (1e21, "1e+21"),
        (1.5e-7, "1.5e-7"),
        (math.inf, "Infinity"),
        (math.nan, "NaN"),
    ],
)
def test_js_number_to_string(value, expected):
    assert js_number_to_string(value) == expected


def test_client_element_rendered_on_server():
    """
    Client elements are rendered on the server with the initial hook
    values, without running effects, and may set event handlers.
    """

    @client
    def Counter(start):
        count, set_count = use_state(start)
        ref = use_ref("r")

        @use_effect
        def _():
            raise AssertionError("effect ran")

        return button(onClick=lambda e: set_count(count + 1))[count, ref[:]]

    assert render_node_to_html(Counter(3)) == "<button>3<!-- -->r</button>"


def test_client_element_children():
    """Children are sent to `yield` the same way the client sends them."""

    @client
    def Wrap():
        children = yield
        return p[repr(children)]

    assert render_node_to_html(Wrap["a"]) == "<p>&#x27;a&#x27;</p>"
    assert (
        render_node_to_html(Wrap["a", "b"]) == "<p>[&#x27;a&#x27;, &#x27;b&#x27;]</p>"
    )


def test_event_handlers_still_rejected_in_server_code():
    """Outside client elements, event handlers remain client-only."""
    with pytest.raises(WrongEnvironmentError):
        button(onClick=lambda e: None)


def test_head_injection():
    page = html[head[title["T"]], body["x"]]
    assert (
        render_node_to_html(page, head_injection="<!--S-->")
        == "<html><head><title>T</title><!--S--></head><body>x</body></html>"
    )
    assert (
        render_node_to_html(html[body["x"]], head_injection="<!--S-->")
        == "<html><body>x<!--S--></body></html>"
    )


def _config(soup: BeautifulSoup) -> dict[str, object]:
    script_el = soup.find("script", id="config")
    assert script_el is not None
    return json.loads(script_el.text)


async def test_page_is_server_rendered(patch_app):  # type: ignore
    """Pages are rendered to HTML on the server and marked for hydration."""
    patch_app("ssr", dependency_source="cdn")
    body_str = (await asgi_get("/")).body()
    assert body_str.startswith("<!DOCTYPE html><html><head><script")
    soup = BeautifulSoup(body_str, "html.parser")
    assert str(soup.body) == (
        '<body><div id="root"><span id="count">5</span>'
        '<span id="ref">ref-value</span><button>Increment</button>'
        '<div class="wrapper">child <span>text</span></div></div></body>'
    )
    assert _config(soup)["hydrate"] is True
    assert soup.find("script", type="react-data") is not None


async def test_html_root_page_is_server_rendered(patch_app):  # type: ignore
    """Blu's scripts are placed in the page's own head."""
    patch_app("ssr/html_root", dependency_source="cdn")
    body_str = (await asgi_get("/")).body()
    assert body_str.startswith(
        '<!DOCTYPE html><html lang="en"><head><title>SSR</title><script'
    )
    assert body_str.endswith(
        '</head><body><p id="greeting">Hello &amp; welcome</p></body></html>'
    )


async def test_ssr_failure_falls_back_to_client_rendering(patch_app):  # type: ignore
    """If server rendering fails, the page is rendered by the client."""
    patch_app("ssr/error", dependency_source="cdn")
    sender = await asgi_get("/")
    status = next(sender)
    assert status["status"] == 200
    soup = BeautifulSoup(sender.body(), "html.parser")
    assert str(soup.body) == "<body></body>"
    assert _config(soup)["hydrate"] is False
