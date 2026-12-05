INTERPRETER = "pyodide"

CLIENT_REQUIREMENTS = [
    "emoji~=2.9.0",
    "six==1.16.0",
    "arrr!=1.0.6",
    "tabulate<=0.9.0",
    "snowballstemmer>=3.0.0,<3.2",  # upper bound keeps the test stable
    "itsdangerous<2.2.0",
    "blinker>1.8.0,<1.10",  # upper bound keeps the test stable
    "attrs===25.4.0",
]
