from blu import client
from blu.html import div, p

__client__ = True


def __page__():
    return MyClientElement


@client
def MyClientElement():
    from importlib.metadata import version

    return div[
        p[f"emoji={version('emoji')}"],
        p[f"six={version('six')}"],
        p[f"arrr={version('arrr')}"],
        p[f"tabulate={version('tabulate')}"],
        p[f"snowballstemmer={version('snowballstemmer')}"],
        p[f"itsdangerous={version('itsdangerous')}"],
        p[f"blinker={version('blinker')}"],
        p[f"attrs={version('attrs')}"],
    ]
