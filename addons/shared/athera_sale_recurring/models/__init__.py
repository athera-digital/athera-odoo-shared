# Order matters: the SQL views in `report` read columns added by `sale_order` and `log`.
from . import plan, product, sale_order, sale_order_line, account_move, log, res_partner, overview, report  # isort: skip
