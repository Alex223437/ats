from typing import Annotated

from pydantic import StringConstraints

# AAPL, BRK.B, BF-B: goes into addresses of the data services and into file names.
Ticker = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,11}$"
    ),
]
