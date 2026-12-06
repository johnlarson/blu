from blu import create_rare_html_element
from blu.html import p


def __page__():
    injected = create_rare_html_element('p><script>alert("xss")</script')
    return p["safe", injected["unsafe"]]
