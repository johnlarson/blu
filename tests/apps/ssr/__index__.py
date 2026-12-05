from blu import client, use_effect, use_ref, use_state
from blu.html import button, div, span

__client__ = True


def __page__():
    return div(id="root")[
        Counter(start=5),
        Wrapper["child ", span["text"]],
    ]


@client
def Counter(start):
    count, set_count = use_state(start)
    ref = use_ref("ref-value")

    @use_effect
    def _():
        raise AssertionError("Effects must not run during server rendering.")

    def handle_click(e):
        set_count(count + 1)

    return (
        span(id="count")[count],
        span(id="ref")[ref[:]],
        button(onClick=handle_click)["Increment"],
    )


@client
def Wrapper():
    return div(className="wrapper")[(yield)]
