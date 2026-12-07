"""Server-wide module: hostname -> database mapping done by the reverse proxy.

Traefik sets ``X-Odoo-Dbfilter: ^<client>_prod$`` on every router of an Odoo instance
(subdomains and client-owned domains alike) and overwrites any value sent by the client.
When the header is present and ``proxy_mode`` is on, it replaces the ``dbfilter`` option;
otherwise Odoo's own ``dbfilter`` applies unchanged.

Load it with ``server_wide_modules = base,rpc,web,athera_dbfilter``.
Minimal re-implementation of OCA ``dbfilter_from_header``, which has no 20.0 port yet.
"""

import re
import sys

from odoo.http import request, router
from odoo.tools import config

HEADER = "HTTP_X_ODOO_DBFILTER"
_original_db_filter = router.db_filter

# Modules that bind ``db_filter`` by name; later imports pick up the patched router attribute.
_TARGETS = ("odoo.http.router", "odoo.http", "odoo.addons.web.controllers.session")


def db_filter(dbs, host=None):
    dbfilter = config["proxy_mode"] and request and request.httprequest.environ.get(HEADER)
    if not dbfilter:
        return _original_db_filter(dbs, host)
    dbfilter_re = re.compile(dbfilter)
    return [db for db in dbs if dbfilter_re.fullmatch(db)]


def post_load():
    for name in _TARGETS:
        module = sys.modules.get(name)
        if module is not None and getattr(module, "db_filter", None) is _original_db_filter:
            module.db_filter = db_filter
