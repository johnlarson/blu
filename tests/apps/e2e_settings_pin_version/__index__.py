from blu import client
from blu.html import div, p

__client__ = True


def __page__():
    return MyClientElement


@client
def MyClientElement():
    import abc

    return div[p[abc.__version__],]
