"""Experimental framework of the ATS platform (diploma thesis).

The package is deliberately independent of FastAPI and the database: experiments
can run from the command line or tests, and the platform calls it through thin
service wrappers. See ``lab/README.md`` for the architecture overview.
"""

__version__ = "0.1.0"
