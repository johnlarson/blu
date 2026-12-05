from blu.html import body, head, html, p, title


def __page__():
    return html(lang="en")[
        head[title["SSR"]],
        body[p(id="greeting")["Hello & welcome"]],
    ]
