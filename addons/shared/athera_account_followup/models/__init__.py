# res_partner must load before followup_partner: the SQL view reads the new partner columns.
from . import followup_level, followup_log, res_partner, followup_partner, overview  # noqa: I001
