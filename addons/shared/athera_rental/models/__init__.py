# Alphabetical order also loads `schedule` (SQL view) after the sale order models whose columns it reads.
from . import (
    overview,
    product,
    res_company,
    res_config_settings,
    res_partner,
    sale_order,
    sale_order_line,
    schedule,
    stock,
)
