"""
Server-side rendering of Blu nodes to HTML, in pure Python.

The output mirrors what React DOM's ``renderToString`` would produce for
the React tree the client builds from the same Blu nodes (see
``blu._client_main``), so that the client can hydrate the markup with
``hydrateRoot`` instead of rendering from scratch.

Client elements are rendered by calling their render functions on the
server. While that happens, hooks behave as they do during React's
server rendering: :func:`blu.use_state` returns its initial value,
:func:`blu.use_ref` returns a fresh :class:`blu.Ref`, and
:func:`blu.use_effect` does nothing.
"""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
import inspect
import math
import re
from typing import Any

from blu._nodes import ClientElement, HTMLElement, Key, Node, ssr_client_render


def render_node_to_html(root: Node, head_injection: str = "") -> str:
    """
    Render ``root`` to an HTML string.

    :param root: The node to render.
    :param head_injection: Markup inserted just before the ``</head>``
        closing tag of the root ``html`` element (or, failing that,
        before ``</body>``, or at the end of the output).
    """
    renderer = _Renderer(head_injection)
    renderer.render(root)
    return renderer.finish()


def is_html_root(root: Node) -> bool:
    """
    Whether the client mounts ``root`` on ``document`` (rather than on
    ``document.body``).
    """
    return isinstance(root, HTMLElement) and root._tagname == "html"


# --- Escaping -----------------------------------------------------------------

_ESCAPE_RE = re.compile(r"[\"&'<>]")
_ESCAPES = {
    '"': "&quot;",
    "&": "&amp;",
    "'": "&#x27;",
    "<": "&lt;",
    ">": "&gt;",
}


def escape(text: str) -> str:
    """Escape text the way React DOM does (``escapeTextForBrowser``)."""
    return _ESCAPE_RE.sub(lambda m: _ESCAPES[m.group(0)], text)


def js_number_to_string(value: int | float) -> str:
    """Format a number the way JavaScript's ``String(number)`` does."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if value.is_integer() and abs(value) < 1e21:
        return str(int(value))
    text = repr(value)
    if "e" in text:
        mantissa, exponent = text.split("e")
        sign = "-" if exponent.startswith("-") else "+"
        text = f"{mantissa}e{sign}{exponent.lstrip('+-').lstrip('0')}"
    return text


# --- Tag and attribute tables (mirroring React DOM) ---------------------------

_VALID_TAG_RE = re.compile(r"^[a-zA-Z][a-zA-Z:._-]*$")
_VALID_ATTRIBUTE_NAME_RE = re.compile(
    r"^[:A-Z_a-zÀ-ÖØ-öø-˿Ͱ-ͽ"
    r"Ϳ-῿‌-‍⁰-↏Ⰰ-⿯、-퟿"
    r"豈-﷏ﷰ-�]"
    r"[:A-Z_a-zÀ-ÖØ-öø-˿Ͱ-ͽ"
    r"Ϳ-῿‌-‍⁰-↏Ⰰ-⿯、-퟿"
    r"豈-﷏ﷰ-�\-.0-9·̀-ͯ‿-⁀]*$"
)

VOID_ELEMENTS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "keygen",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)

# Elements whose leading newline is swallowed by the HTML parser.
_NEWLINE_EATING_ELEMENTS = frozenset({"listing", "pre", "textarea"})

# Elements whose text content is not escaped by the HTML parser.
_RAW_TEXT_ELEMENTS = frozenset({"script", "style"})

# Props that are never rendered as attributes.
_RESERVED_PROPS = frozenset(
    {
        "children",
        "dangerouslySetInnerHTML",
        "defaultChecked",
        "defaultValue",
        "innerHTML",
        "key",
        "ref",
        "suppressContentEditableWarning",
        "suppressHydrationWarning",
    }
)

_ATTRIBUTE_ALIASES = {
    "acceptCharset": "accept-charset",
    "className": "class",
    "htmlFor": "for",
    "httpEquiv": "http-equiv",
    # SVG
    "accentHeight": "accent-height",
    "alignmentBaseline": "alignment-baseline",
    "arabicForm": "arabic-form",
    "baselineShift": "baseline-shift",
    "capHeight": "cap-height",
    "clipPath": "clip-path",
    "clipRule": "clip-rule",
    "colorInterpolation": "color-interpolation",
    "colorInterpolationFilters": "color-interpolation-filters",
    "colorProfile": "color-profile",
    "colorRendering": "color-rendering",
    "dominantBaseline": "dominant-baseline",
    "enableBackground": "enable-background",
    "fillOpacity": "fill-opacity",
    "fillRule": "fill-rule",
    "floodColor": "flood-color",
    "floodOpacity": "flood-opacity",
    "fontFamily": "font-family",
    "fontSize": "font-size",
    "fontSizeAdjust": "font-size-adjust",
    "fontStretch": "font-stretch",
    "fontStyle": "font-style",
    "fontVariant": "font-variant",
    "fontWeight": "font-weight",
    "glyphName": "glyph-name",
    "glyphOrientationHorizontal": "glyph-orientation-horizontal",
    "glyphOrientationVertical": "glyph-orientation-vertical",
    "horizAdvX": "horiz-adv-x",
    "horizOriginX": "horiz-origin-x",
    "imageRendering": "image-rendering",
    "letterSpacing": "letter-spacing",
    "lightingColor": "lighting-color",
    "markerEnd": "marker-end",
    "markerMid": "marker-mid",
    "markerStart": "marker-start",
    "overlinePosition": "overline-position",
    "overlineThickness": "overline-thickness",
    "paintOrder": "paint-order",
    "panose-1": "panose-1",
    "pointerEvents": "pointer-events",
    "renderingIntent": "rendering-intent",
    "shapeRendering": "shape-rendering",
    "stopColor": "stop-color",
    "stopOpacity": "stop-opacity",
    "strikethroughPosition": "strikethrough-position",
    "strikethroughThickness": "strikethrough-thickness",
    "strokeDasharray": "stroke-dasharray",
    "strokeDashoffset": "stroke-dashoffset",
    "strokeLinecap": "stroke-linecap",
    "strokeLinejoin": "stroke-linejoin",
    "strokeMiterlimit": "stroke-miterlimit",
    "strokeOpacity": "stroke-opacity",
    "strokeWidth": "stroke-width",
    "textAnchor": "text-anchor",
    "textDecoration": "text-decoration",
    "textRendering": "text-rendering",
    "transformOrigin": "transform-origin",
    "underlinePosition": "underline-position",
    "underlineThickness": "underline-thickness",
    "unicodeBidi": "unicode-bidi",
    "unicodeRange": "unicode-range",
    "unitsPerEm": "units-per-em",
    "vAlphabetic": "v-alphabetic",
    "vHanging": "v-hanging",
    "vIdeographic": "v-ideographic",
    "vMathematical": "v-mathematical",
    "vectorEffect": "vector-effect",
    "vertAdvY": "vert-adv-y",
    "vertOriginX": "vert-origin-x",
    "vertOriginY": "vert-origin-y",
    "wordSpacing": "word-spacing",
    "writingMode": "writing-mode",
    "xHeight": "x-height",
    "xlinkActuate": "xlink:actuate",
    "xlinkArcrole": "xlink:arcrole",
    "xlinkHref": "xlink:href",
    "xlinkRole": "xlink:role",
    "xlinkShow": "xlink:show",
    "xlinkTitle": "xlink:title",
    "xlinkType": "xlink:type",
    "xmlBase": "xml:base",
    "xmlLang": "xml:lang",
    "xmlSpace": "xml:space",
    "xmlnsXlink": "xmlns:xlink",
}

# Rendered as an empty attribute when truthy, omitted when falsy.
_BOOLEAN_PROPS = frozenset(
    {
        "allowFullScreen",
        "async",
        "autoFocus",
        "autoPlay",
        "checked",
        "controls",
        "default",
        "defer",
        "disabled",
        "disablePictureInPicture",
        "disableRemotePlayback",
        "formNoValidate",
        "hidden",
        "inert",
        "itemScope",
        "loop",
        "multiple",
        "muted",
        "noModule",
        "noValidate",
        "open",
        "playsInline",
        "readOnly",
        "required",
        "reversed",
        "scoped",
        "seamless",
        "selected",
    }
)

# Booleans are rendered as the strings "true" / "false".
_BOOLEANISH_STRING_PROPS = frozenset(
    {
        "autoReverse",
        "contentEditable",
        "draggable",
        "externalResourcesRequired",
        "focusable",
        "preserveAlpha",
        "spellCheck",
        "value",
    }
)

# ``True`` renders as an empty attribute, other values as strings.
_OVERLOADED_BOOLEAN_PROPS = frozenset({"capture", "download"})

# CSS properties that take plain numbers (no implicit "px").
_UNITLESS_CSS_PROPS = frozenset(
    {
        "animationIterationCount",
        "aspectRatio",
        "borderImageOutset",
        "borderImageSlice",
        "borderImageWidth",
        "boxFlex",
        "boxFlexGroup",
        "boxOrdinalGroup",
        "columnCount",
        "columns",
        "flex",
        "flexGrow",
        "flexPositive",
        "flexShrink",
        "flexNegative",
        "flexOrder",
        "gridArea",
        "gridRow",
        "gridRowEnd",
        "gridRowSpan",
        "gridRowStart",
        "gridColumn",
        "gridColumnEnd",
        "gridColumnSpan",
        "gridColumnStart",
        "fontWeight",
        "lineClamp",
        "lineHeight",
        "opacity",
        "order",
        "orphans",
        "scale",
        "tabSize",
        "widows",
        "zIndex",
        "zoom",
        "fillOpacity",
        "floodOpacity",
        "stopOpacity",
        "strokeDasharray",
        "strokeDashoffset",
        "strokeMiterlimit",
        "strokeOpacity",
        "strokeWidth",
        "MozAnimationIterationCount",
        "MozBoxFlex",
        "MozBoxFlexGroup",
        "MozLineClamp",
        "msAnimationIterationCount",
        "msFlex",
        "msZoom",
        "msFlexGrow",
        "msFlexNegative",
        "msFlexOrder",
        "msFlexPositive",
        "msFlexShrink",
        "msGridColumn",
        "msGridColumnSpan",
        "msGridRow",
        "msGridRowSpan",
        "WebkitAnimationIterationCount",
        "WebkitBoxFlex",
        "WebKitBoxFlexGroup",
        "WebkitBoxOrdinalGroup",
        "WebkitColumnCount",
        "WebkitColumns",
        "WebkitFlex",
        "WebkitFlexGrow",
        "WebkitFlexPositive",
        "WebkitFlexShrink",
        "WebkitLineClamp",
    }
)

_UPPERCASE_RE = re.compile(r"([A-Z])")


def _hyphenate_style_name(name: str) -> str:
    if name.startswith("--"):
        return name
    hyphenated = _UPPERCASE_RE.sub(r"-\1", name).lower()
    if hyphenated.startswith("ms-"):
        hyphenated = "-" + hyphenated
    return hyphenated


def _style_value(name: str, value: Any) -> str | None:
    if value is None or isinstance(value, bool) or value == "":
        return None
    if isinstance(value, (int, float)):
        if value != 0 and not name.startswith("--") and name not in _UNITLESS_CSS_PROPS:
            return js_number_to_string(value) + "px"
        return js_number_to_string(value)
    return str(value).strip()


def _style_to_string(style: Any) -> str | None:
    if not isinstance(style, Mapping):
        return None
    declarations: list[str] = []
    for name, value in style.items():
        css_value = _style_value(name, value)
        if css_value is None:
            continue
        declarations.append(
            f"{escape(_hyphenate_style_name(name))}:{escape(css_value)}"
        )
    return ";".join(declarations) if declarations else None


def _attribute_value_to_string(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return js_number_to_string(value)
    if isinstance(value, (list, tuple)):
        return ",".join(
            "" if x is None else _attribute_value_to_string(x) for x in value
        )
    return str(value)


def _render_attribute(name: str, value: Any) -> str:
    """Render a single prop as `` name="value"`` (or ``""``)."""
    if name in _RESERVED_PROPS:
        return ""
    if name.startswith("on"):
        # Event handlers are attached during hydration, never rendered.
        return ""
    if callable(value) and not isinstance(value, str):
        return ""
    if name == "style":
        style = _style_to_string(value)
        return "" if style is None else f' style="{style}"'
    attr_name = _ATTRIBUTE_ALIASES.get(name, name)
    if not _VALID_ATTRIBUTE_NAME_RE.match(attr_name):
        return ""
    if value is None:
        return ""
    if name in _BOOLEAN_PROPS:
        return f' {attr_name}=""' if value else ""
    if name in _OVERLOADED_BOOLEAN_PROPS:
        if value is True:
            return f' {attr_name}=""'
        if value is False:
            return ""
        return f' {attr_name}="{escape(_attribute_value_to_string(value))}"'
    if isinstance(value, bool):
        lower = attr_name.lower()
        if (
            name in _BOOLEANISH_STRING_PROPS
            or lower.startswith("data-")
            or lower.startswith("aria-")
        ):
            return f' {attr_name}="{"true" if value else "false"}"'
        # React drops booleans passed to non-boolean attributes.
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    if not isinstance(value, (str, int, float, list, tuple)):
        # Objects with no meaningful string form (refs, dicts, ...).
        return ""
    return f' {attr_name}="{escape(_attribute_value_to_string(value))}"'


# --- Renderer -----------------------------------------------------------------


class _Renderer:
    """
    Walks a Blu node tree exactly the way the client converts it into a
    React tree, emitting the markup React DOM's server renderer would.
    """

    def __init__(self, head_injection: str):
        self._chunks: list[str] = []
        self._last_was_text = False
        self._head_injection = head_injection
        self._injected = not head_injection
        self._root_is_html = False
        self._depth = 0
        self._select_values: list[Any] = []

    # Public ------------------------------------------------------------------

    def render(self, root: Node):
        self._root_is_html = is_html_root(root)
        self._node(root)

    def finish(self) -> str:
        if not self._injected:
            self._chunks.append(self._head_injection)
            self._injected = True
        return "".join(self._chunks)

    # Nodes -------------------------------------------------------------------

    def _node(self, node: Any):
        # Order matters and matches blu._client_main.micropython.get_react_node.
        if isinstance(node, ClientElement):
            self._node(render_client_element(node))
        elif isinstance(node, Key):
            self._children(node._children)
        elif isinstance(node, tuple):
            self._children(node)
        elif isinstance(node, str):
            self._text(node)
        elif isinstance(node, HTMLElement):
            self._element(node)
        elif node is None:
            pass
        elif _is_iterable(node):
            self._children(node)
        else:
            self._text(str(node))

    def _children(self, children: Iterable[Any]):
        for child in children:
            self._node(child)

    def _text(self, text: str):
        if text == "":
            return
        if self._last_was_text:
            # Lets the client split adjacent text nodes when hydrating.
            self._chunks.append("<!-- -->")
        self._chunks.append(escape(text))
        self._last_was_text = True

    def _raw(self, markup: str):
        self._chunks.append(markup)
        self._last_was_text = False

    # Elements ----------------------------------------------------------------

    def _element(self, element: HTMLElement):
        tag = element._tagname
        if not _VALID_TAG_RE.match(tag):
            raise ValueError(f"Invalid tag name: {tag!r}")
        props = dict(element._attrs)
        children: list[Any] = list(element._children)

        if tag == "input":
            props = self._input_props(props)
        elif tag == "option":
            props = self._option_props(props, children)
        elif tag == "textarea":
            children = self._textarea_children(props, children)
            props.pop("value", None)
        select_value = None
        if tag == "select":
            select_value = props.pop("value", props.pop("defaultValue", None))
            props.pop("defaultValue", None)

        attrs = "".join(_render_attribute(k, v) for k, v in props.items())
        if tag in VOID_ELEMENTS:
            # renderToString writes void tags as "<br/>".
            self._raw(f"<{tag}{attrs}/>")
            return
        self._raw(f"<{tag}{attrs}>")

        self._depth += 1
        is_select = tag == "select"
        if is_select:
            self._select_values.append(select_value)
        try:
            inner_html = props.get("dangerouslySetInnerHTML")
            if isinstance(inner_html, Mapping) and "__html" in inner_html:
                html = inner_html["__html"]
                if html is not None:
                    self._raw(str(html))
            elif tag in _RAW_TEXT_ELEMENTS:
                self._raw(_raw_text(tag, children))
            else:
                if (
                    tag in _NEWLINE_EATING_ELEMENTS
                    and children
                    and isinstance(children[0], str)
                    and children[0].startswith("\n")
                ):
                    self._raw("\n")
                self._children(children)
        finally:
            if is_select:
                self._select_values.pop()
            self._depth -= 1

        if (
            not self._injected
            and self._root_is_html
            and self._depth == 1
            and tag in ("head", "body")
        ):
            self._raw(self._head_injection)
            self._injected = True
        self._raw(f"</{tag}>")

    def _input_props(self, props: dict[str, Any]) -> dict[str, Any]:
        if "value" not in props and "defaultValue" in props:
            props["value"] = props["defaultValue"]
        if "checked" not in props and "defaultChecked" in props:
            props["checked"] = props["defaultChecked"]
        return props

    def _option_props(self, props: dict[str, Any], children: list[Any]):
        if not self._select_values:
            return props
        selected = self._select_values[-1]
        if selected is None:
            return props
        value = props.get("value")
        if value is None:
            value = "".join(c for c in children if isinstance(c, str))
        value_str = _attribute_value_to_string(value)
        if isinstance(selected, (list, tuple)):
            is_selected = any(
                _attribute_value_to_string(v) == value_str for v in selected
            )
        else:
            is_selected = _attribute_value_to_string(selected) == value_str
        if is_selected:
            props = {**props, "selected": True}
        return props

    def _textarea_children(self, props: dict[str, Any], children: list[Any]):
        value = props.get("value", props.get("defaultValue"))
        if value is None:
            return children
        return [_attribute_value_to_string(value)]


def _raw_text(tag: str, children: list[Any]) -> str:
    text = "".join(_flatten_text(children))
    # Keep the content from closing its own element early.
    return re.sub(rf"</({tag})", r"<\\/\1", text, flags=re.IGNORECASE)


def _flatten_text(children: Iterable[Any]) -> Iterator[str]:
    for child in children:
        if child is None:
            continue
        if isinstance(child, str):
            yield child
        elif isinstance(child, (Key,)):
            yield from _flatten_text(child._children)
        elif _is_iterable(child) and not isinstance(child, HTMLElement):
            yield from _flatten_text(child)
        else:
            yield str(child)


def _is_iterable(obj: Any) -> bool:
    return hasattr(obj, "__iter__")


# --- Client elements ----------------------------------------------------------


def render_client_element(element: ClientElement) -> Any:
    """
    Call ``element``'s render function the way the client does, and
    return the node it renders.
    """
    with _client_render():
        result = element._renderer(*element._args, **element._kwargs)
        if not inspect.isgenerator(result):
            return result
        children = list(element._children)
        next(result)
        try:
            if len(children) == 1:
                result.send(children[0])
            else:
                result.send(children)
        except StopIteration as stop:
            return stop.value
        raise RuntimeError(
            f"Render function {element._renderer.__qualname__} used "
            "`yield` more than once."
        )


@contextmanager
def _client_render():
    token = ssr_client_render.set(True)
    try:
        yield
    finally:
        ssr_client_render.reset(token)
