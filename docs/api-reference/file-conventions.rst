File Conventions
================

A Blu app is defined by the :ref:`special files <api-reference/file-conventions:Special Files>` under its ``app/`` directory. The ``app/`` directory should be placed in the project root (this is the working directory where you run the development server using the ``blu`` command).

Note that some special files' behavior is influenced by :ref:`the directories in their paths <api-reference/file-conventions:Directories>`, relative to the ``app/`` directory.

You can also put :ref:`static files <api-reference/file-conventions:Static Files>` in the ``app/`` directory.


Directories
-----------

Any directory placed under the ``app/`` directory is used for file-based routing. Each directory represents one of the slash-separated segments in an HTTP request's URL path.

The behavior of certain special files like __index__.py is influenced by the paths of the segment directories they are under.

Each directory type follows a specified pattern for directory name and has set behavior.

**{**\ *literal_segment*\ **}**
+++++++++++++++++++++++++++++++

``^(?P<literal_segment>(?!_).\*[^_])$``

(no leading or trailing underscores; *literal_segment* is the directory name)

A static route segment. Matches a URL path segment that equals *literal_segment*.

.. code-block:: python
    :caption: app/hello/__index__.py

    from blu.html import p


    def __page__():
        return p['Hello, World!']

.. code-block:: html
    :caption: GET /hello

    <p>Hello, World!</p>

**_{**\ *route_param_name*\ **}_**
++++++++++++++++++++++++++++++++++

``^_(?P<route_param_name>[^\W\d_]|[^\W\d_][\w]*[^\W_])_$``

(*route_param_name*, surrounded by single underscores, where *route_param_name* is a valid python identifier that doesn't start or end with an underscore)

A dynamic route segment. Matches any path segment.

*route_param_name* is passed down to the handler under this segment that matches the URL path, if any.

.. code-block:: python
    :caption: app/_slug_/__index__.py

    from blu.html import p

    
    def __page__(slug):
        return p['The slug value is: ', slug]

.. code-block:: html
    :caption: GET /some-slug-value

    <p>The slug value is: some-slug-value</p>

Special Files
-------------

These files specify the behavior of your app. Some handle routes based on the location of the special file; others go at the top-level of the ``app/`` directory and specify app-wide behavior.

__index__.py
++++++++++++

Handles a request whose full URL matches all directories in the path to this file from the ``app/`` directory.

::

    app/
      foo/
        bar/
          __index__.py
    
    # Matches
    /foo/bar

    # Doesn't match
    /
    /foo
    /foo/baz
    /foo/some/other/path
    /foo/bar/extra/segments

An __index__.py file should have the following top-level function:

.. py:function:: __page__(***url) -> blu.Node | blu.Response
    :no-index:

    Handle a request whose URL path is matched by this file.

    .. code-block:: python
        :caption: app/static_segment/_slug_/__index__.py

        from blu.html import p

        
        def __page__(slug, *, q):
            return (
                p['The slug value is: ', slug],
                p['The query param value is: ', q],
            )

    .. code-block:: html
        :caption: GET /static_segment/some-slug-value?q=some-query-value

        <p>The slug value is: some-slug-value</p>
        <p>The query param value is: some-query-value</p>

    :param url: (see :ref:`file-conventions/files/what-does-triple-star-url-mean`)
    
    :return: - If an instance of :type:`blu.Node`, the page that should be sent in the HTTP response.

        - If an instance of :type:`blu.Response`, the HTTP response that should be sent.


__default__.py
++++++++++++++

Handles a request for which the directories in the path to this file from the ``app/`` directory match a prefix of the URL path, if no other handler file at or below this level matches the URL.

::

    app/
        foo/
          __default__.py
          bar/
            __index__.py

    
    # Matches
    /foo
    /foo/baz
    /foo/some/other/path

    # Doesn't match
    /foo/bar
    /
    /hello

A __default__.py file should have the following top-level function:

.. py:function:: __page__(***url) -> blu.Node | blu.Response
    :no-index:

    Handle a request whose URL path is matched by this file.
    
    .. code-block:: python
        :caption: app/static_segment/_slug_/__default__.py

        from blu.html import p

        
        def __page__(slug, path__, *, q):
            return (
                p['The slug value is: ', slug],
                p['The remaining path is: ', path],
                p['The query param value is: ', q],
            )

    .. code-block:: html
        :caption: GET /static_segment/some-slug-value/some/extra/path?q=some-query-value

        <p>The slug value is: some-slug-value</p>
        <p>The remaining path is: some/extra/path</p>
        <p>The query param value is: some-query-value</p>

    :param url: (see :ref:`file-conventions/files/what-does-triple-star-url-mean`)

    :return: - If an instance of :type:`blu.Node`, the page that should be sent in the HTTP response.

        - If an instance of :type:`blu.Response`, the HTTP response that should be sent.



__settings__.py
+++++++++++++++

Configuration for your Blu app.

.. code-block:: python
    :caption: app/__settings__.py

    INTERPRETER = 'pyodide'

    CLIENT_REQUIREMENTS = ['arrr', 'aiohttp']

Must be placed in the root of the ``app/`` directory, i.e. the app directory must be the immediate parent of __settings__.py.

A __settings__.py file is not required, and an app without a __settings__.py file will be treated the same as an app whose __settings__.py is empty.

A __settings__.py file can have any of the following settings:

.. data:: CLIENT_REQUIREMENTS
    :type: list[str]
    :value: []

    The Python libraries that Blu should install in the client environment.
    
    .. code-block:: python

        CLIENT_REQUIREMENTS = ['abc', 'io']

    ``CLIENT_REQUIREMENTS`` accepts any `PEP 440-compliant version specifiers <https://peps.python.org/pep-0440/#version-specifiers>`_:

    .. code-block:: python

        CLIENT_REQUIREMENTS = ['abc==0.0.1', 'fnmatch~=0.6.0']

    If using the default Python interpreter, ``CLIENT_REQUIREMENTS`` can include any packages from the `micropython-lib repository <https://github.com/micropython/micropython-lib>`_, under the ``python-stdlib/``, ``python-ecosys/``, ``micropython/``, or ``unix-ffi/`` directories.

    .. code-block:: python

        CLIENT_REQUIREMENTS = ['bluetooth', 'io']

    If :doc:`opting in to Pyodide </appendices/choosing-an-interpreter>`, ``CLIENT_REQUIREMENTS`` can include any values that can be passed in as requirements to Pyodide's `micropip.install() <https://micropip.pyodide.org/en/stable/project/api.html#micropip.install>`_ function.

    .. code-block:: python

        CLIENT_REQUIREMENTS = ['arrr', 'emoji']

.. data:: DEPENDENCY_SOURCE
    :type: typing.Literal['self-hosted', 'cdn']
    :value: 'self-hosted'

    Where the user's browser should download client-side dependencies from.

    .. code-block:: python

        DEPENDENCY_SOURCE = 'cdn'

    - If ``'self-hosted'``, the app server will download all client-side dependencies at startup and they will be served from the app server.
    - If ``'cdn'``, all dependencies will be served from content delivery networks. Blu does not control these content delivery networks and cannot make any gaurantees about their uptime.

.. data:: INTERPRETER
    :type: typing.Literal['micropython', 'pyodide']
    :value: 'micropython'

    The Python interpreter to use for client-side code.

    .. code-block:: python

        INTERPRETER = 'pyodide'
    
    See :doc:`/appendices/choosing-an-interpreter` for more details.

.. data:: SECRET_KEY
    :type: str | None
    :value: None

    A secret key used to sign session data. Required in order to use
    :data:`blu.session`.

    .. code-block:: python

        SECRET_KEY = '...'

    .. warning::

       Keep this key secret. Do not include it in version control.
       Anyone with this key has the ability to forge session data.

.. data:: SESSION_TIMEOUT
    :type: int | None
    :value: None

    The number of seconds a session should stay valid. If ``None``, it
    never times out.

    .. code-block:: python

        SESSION_TIMEOUT = 3600


.. _file-conventions/files/what-does-triple-star-url-mean:

What does *\*\*\*url* mean?
+++++++++++++++++++++++++++

In this document, when a handler has ``***url`` in its call signature, that means that when you create that type of handler, you can capture information from the page URL in the function signature as follows:

Capturing route parameters
^^^^^^^^^^^^^^^^^^^^^^^^^^

You can capture route parameters from dynamic route segments by passing them in as arguments:

.. code-block:: python
    :caption: app/employees/_employee_id_/time_punch/_date_/__index__.py

    from blu.html import p


    def __page__(employee_id, date):
        return p[
            'Time punch info for employee #',
            employee_id,
            ' on ',
            date,
        ]

.. code-block:: html
    :caption: GET /employees/2345820390/time_punch/2024-12-01

    <p>Time punch info for employee #2345820390 on 2024-12-01</p>

Capturing query parameters
^^^^^^^^^^^^^^^^^^^^^^^^^^

Any arguments specified after ``*`` in your call signature will capture query parameters instead of route parameters:

.. code-block:: python
    :caption: app/_id_/__index__.py

    from blu.html import p

    def __page__(id, *, foo):
        return (
            p['ID:', id],
            p['foo:', foo],
        )

.. code-block:: html
    :caption: GET /123?foo=3

    <p>ID: 123</p>
    <p>foo: 3</p>


You can capture query parameters without route parameters:

.. code-block:: python
    :caption: app/greet_me/__index__.py

    from blu.html import p


    def __page__(*, my_name):
        return p['Hello ', my_name, '!']

.. code-block:: html
    :caption: GET /greet_me?my_name=Kevin

    <p>Hello Kevin!</p>

You can set default values for query parameters:

.. code-block:: python
    :caption: app/greet_me/__index__.py

    from blu.html import p


    def __page__(*, my_name='World'):
        return p['Hello ', my_name, '!']

.. code-block:: html
    :caption: GET /greet_me

    <p>Hello World!</p>

You can also use ``**kwargs`` for query parameters:

.. code-block:: python
    :caption: app/greet_me/__index__.py

    from blu.html import p


    def __page__(**kwargs):
        greeting = kwargs.get('greeting', 'Hello')
        return p[greeting, '!']

.. code-block:: html
    :caption: GET /greet_me?greeting=Hi

    <p>Hi!</p>

.. note::

    If you capture query parameters using ``**kwargs`` while also capturing route paramaters, use ``/`` to avoid name collisions:

    .. code-block:: python
        :caption: app/show_params/__index__.py

        from blu.html import p


        def __page__(x, /, **kwargs):
            return p[
                div['x: ', x],
                div['**kwargs:'],
                ul[
                    li[f'{k}: ', v] for k, v in **kwargs
                ],
            ]

.. code-block:: html
    :caption: GET /show_params/A?x=1&y=2&z=3

    <p>
        <div>x: A</div>
        <div>**kwargs:</div>
        <ul>
            <li>x: 1</li>
            <li>y: 2</li>
            <li>z: 3</li>
        </ul>
    </p>


This can also be paired with non-``**kwarg`` query parameters:

.. code-block:: python
    :caption: app/greet_me/__index__.py

    from blu.html import p


    def __page__(*, my_name, **kwargs):
        greeting = kwargs.get('greeting', 'Hello')
        return p[greeting, ' ', my_name, '!']

.. code-block:: html
    :caption: GET /greet_me?my_name=Kevin&greeting=Hi

    <p>Hi Kevin!</p>


Capturing the remaining path
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Since a call to a ``__page__`` handler in a ``__default__.py`` file usually results from a partial URL match rather than a full match, it can be useful to access the remaining, unmatched portion at the end of the URL path. You can capture this by including an argument whose name ends with ``__`` (double underscore):

.. code-block:: python
    :caption: app/foo/__default__.py

    from blu.html import p

    def __page__(path__):
        return p['Remaining path: ', path__]

.. code-block:: html
    :caption: GET /foo/bar/baz

    <p>Remaining path: bar/baz</p>

This can be used alongside route parameters and query parameters. In this case, it should come before the ``*``:

.. code-block:: python
    :caption: app/_id_/__default__.py

    from blu.html import p

    def __page__(id, path__, *, baz):
        return (
            p['ID: ', id],
            p['Remaining path: ', path__],
            p['baz: ', baz],
        )

.. code-block:: html
    :caption: GET /123/foo/bar?baz=3

    <p>ID: 123</p>
    <p>Remaining path: foo/bar</p>
    <p>baz: 3</p>

An ``__index__.py`` file, however, is only matched using a full match, so it never has any remaining, unmatched URL path segments. Because of this, the remaining path argument will always evaluate to ``''`` in an ``__index__.py`` file's ``__page__`` handler:

.. code-block:: python
    :caption: app/foo/__index__.py

    from blu.html import p

    def __page__(path__):
        return p['Remaining path: ', path__]

.. code-block:: html
    :caption: GET /foo/bar/baz

    <p>Remaining path: </p>


All Python Modules
------------------

The following module-level attribute has special meaning in any Python module under the ``app`` module:

.. py:data:: __client__
    :type: bool


.. code-block:: python

    from blu import client

    __client__ = True


    @client
    def Hello():
        return 'Hello, World!'


Set a module's ``__client__`` attribute to ``True`` in order to make the module available client-side.

.. note::
    Because Blu uses static analysis to read ``__client__``'s value, the source code must include the exact text ``__client__ = True`` as a top-level statement in order for the module to be available client-side. For example, the following will *not* work:

    .. code:: python

        __client__ = 1 + 1 == 2


    .. code:: python
        
        if 1 + 1 == 2:
            __client__ = True


If a module does not have a ``__client__`` attribute set to ``True``, it will not be available to run client-side. For example, trying to use the :func:`ClientElement <blu.ClientElement>` ``Hello`` shown in the following example will fail, because the user's browser will attempt to render ``Hello``, but will raise an :class:`ImportError` when trying to import ``Hello`` because the module it is in doesn't exist in the client environment:

.. code-block:: python

    from blu import client


    @client
    def Hello():
        return 'Hello, World!'

To fix this, use the ``__client__`` module attribute:

.. code-block:: python

    from blu import client

    __client__ = True


    @client
    def Hello():
        return 'Hello, World!'


Static Files
------------

Any non-Python file under the ``app/`` directory will be treated as a static file and will be served from the path it is at relative to the ``app/`` directory.

For example, if you have a text file at ``app/path/to/file.txt``, you will be able to download that file from ``/path/to/file.txt``.

.. note::

    Static files are served statically even if they are under a dynamic route. So if you have a file at ``app/_id_/file.txt``, then sending a request to ``/some-id/file.txt`` will result in an HTTP 404 error. Instead, you would access the file at ``/_id_/file.txt``.



