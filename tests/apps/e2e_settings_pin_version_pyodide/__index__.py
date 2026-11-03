from blu import client
from blu.html import div, p

__client__ = True


def __page__():
    return MyClientElement


@client
def MyClientElement():
    import emoji

    return div[p[emoji.__version__],]
