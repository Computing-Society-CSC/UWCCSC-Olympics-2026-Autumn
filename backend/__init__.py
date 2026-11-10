# Package entrypoint (optional)
from . import core
from . import routes_public  # noqa: F401
from . import routes_management  # noqa: F401
from . import routes_sports  # noqa: F401

app = core.app
