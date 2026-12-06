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
from blu._mPickle import mpickle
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


# --- Robustness and security --------------------------------------------------


@pytest.mark.parametrize(
    "props",
    [
        {"onClick": "alert(1)"},
        {"onclick": "alert(1)"},
        {"onMouseOver": "alert(1)"},
    ],
)
def test_string_event_handlers_never_rendered(props):
    """
    Event-handler attributes are dropped even when given as strings, so
    a client element can't inject inline JavaScript into the page.
    """

    @client
    def Link():
        return div(props)["x"]

    assert render_node_to_html(Link) == "<div>x</div>"


def test_attribute_values_cannot_break_out_of_quotes():
    rendered = render_node_to_html(div(title='"><script>alert(1)</script>'))
    assert rendered == (
        '<div title="&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;"></div>'
    )
    assert "<script>" not in rendered


def test_invalid_tag_name_rejected():
    from blu import create_rare_html_element

    bad = create_rare_html_element("p><script")
    with pytest.raises(ValueError, match="Invalid tag name"):
        render_node_to_html(bad)


async def test_invalid_tag_name_page_falls_back_to_client(patch_app):  # type: ignore
    """
    A tag name that would inject markup is never written into the
    page; the page falls back to client-side rendering instead.
    """
    patch_app("ssr/invalid_tag", dependency_source="cdn")
    body_str = (await asgi_get("/")).body()
    assert 'alert("xss")' not in body_str.split('type="react-data"')[0]
    soup = BeautifulSoup(body_str, "html.parser")
    assert str(soup.body) == "<body></body>"
    assert _config(soup)["hydrate"] is False


@pytest.mark.parametrize(
    ("props", "expected"),
    [
        ({"style": "color: red"}, ""),
        ({"title": {"a": 1}}, ""),
        ({"title": math.nan}, ""),
        ({"download": False}, ""),
        ({"className": ["a", "b"]}, ' class="a,b"'),
        ({"data-flags": [True, None, 2.0]}, ' data-flags="true,,2"'),
    ],
)
def test_unusual_attribute_values(props, expected):
    """Unusual values render the way JavaScript would stringify them."""
    assert render_node_to_html(div(props)) == f"<div{expected}></div>"


# --- Hooks --------------------------------------------------------------------


def test_state_setter_is_harmless_during_server_render():
    """
    Calling a state setter while rendering on the server neither raises
    nor changes what is rendered.
    """

    @client
    def Eager():
        value, set_value = use_state("initial")
        set_value("changed")
        return p[value]

    assert render_node_to_html(Eager) == "<p>initial</p>"


def test_each_render_gets_a_fresh_ref():
    """
    Refs don't leak between server renders (e.g. between requests from
    different users).
    """

    @client
    def Visits():
        ref = use_ref(0)
        ref[:] = ref[:] + 1
        return p[ref[:]]

    assert render_node_to_html(Visits) == "<p>1</p>"
    assert render_node_to_html(Visits) == "<p>1</p>"


def test_render_function_yielding_twice_is_an_error():
    @client
    def Greedy():
        yield
        yield
        return p["never"]

    with pytest.raises(RuntimeError, match="more than once"):
        render_node_to_html(Greedy["x"])


# --- Forms --------------------------------------------------------------------


def test_select_multiple_values():
    node = select(multiple=True, value=["a", "c"])[
        option(value="a")["A"],
        option(value="b")["B"],
        option(value="c")["C"],
    ]
    assert render_node_to_html(node) == (
        '<select multiple=""><option value="a" selected="">A</option>'
        '<option value="b">B</option>'
        '<option value="c" selected="">C</option></select>'
    )


def test_select_without_value_selects_nothing():
    node = select[option(value="a")["A"]]
    assert render_node_to_html(node) == '<select><option value="a">A</option></select>'


def test_option_outside_select():
    assert render_node_to_html(option(value="a")["A"]) == '<option value="a">A</option>'


def test_option_matches_select_value_by_string():
    """A numeric select value matches an option's string value, as in React."""
    node = select(value=2)[option(value="1")["one"], option(value="2")["two"]]
    assert '<option value="2" selected="">two</option>' in render_node_to_html(node)


def test_textarea_without_value_uses_children():
    assert render_node_to_html(textarea["hello"]) == "<textarea>hello</textarea>"


def test_script_children_are_flattened():
    node = script["var a = ", 1, ";", None, Key("k")[" var b = 2;"], ["//x"]]
    assert render_node_to_html(node) == "<script>var a = 1; var b = 2;//x</script>"


# --- Page structure -----------------------------------------------------------


def test_head_injection_without_head_or_body():
    """Scripts are still included when an html root has no head or body."""
    assert (
        render_node_to_html(html["x"], head_injection="<!--S-->")
        == "<html>x</html><!--S-->"
    )


def test_head_injection_only_in_top_level_head():
    """A nested head-like element doesn't receive the page's scripts."""
    page = html[head[title["T"]], body[div[head]]]
    assert render_node_to_html(page, head_injection="<!--S-->").count("<!--S-->") == 1
    assert "<title>T</title><!--S--></head>" in render_node_to_html(
        page, head_injection="<!--S-->"
    )


# --- Server/client consistency -----------------------------------------------


@client
def Greeting(name, punctuation="!"):
    children = yield
    return p[f"Hello, {name}{punctuation}", children]


@pytest.mark.parametrize(
    "node",
    [
        Greeting("Ann"),
        Greeting("Bob", punctuation="?")["child"],
        Greeting("Cy", key=3)[span["a"], "b"],
        div[[Greeting("Di", key=i) for i in range(2)]],
    ],
)
def test_pickled_tree_renders_identically(node):
    """
    The tree the client unpickles renders to the same HTML as the tree
    the server rendered, which hydration depends on.
    """
    round_tripped = mpickle.loads(mpickle.dumps(node))  # type: ignore
    assert render_node_to_html(round_tripped) == render_node_to_html(node)
