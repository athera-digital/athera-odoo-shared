# Sample data for scripts/e2e/stock_barcode.py, for `odoo shell` on a throwaway DB with athera_stock_barcode:
#
#   odoo shell -d <db> --no-http < scripts/e2e/stock_barcode_data.py
#
# Sets the admin password to "admin" (throwaway DB only), adds a shelf with barcode LOC-RAK-A1, three products with
# barcodes (one tracked by lot), the barcode OP-WH-IN on the receipt type, one receipt and 7 units on the shelf.


def main(env):
    group = env.ref
    env.ref("base.user_admin").write(
        {
            "password": "admin",
            "group_ids": [
                (4, group("stock.group_stock_multi_locations").id),
                (4, group("stock.group_production_lot").id),
            ],
        }
    )
    wh = env["stock.warehouse"].search([], limit=1)
    shelf = env["stock.location"].create({"name": "Rak A1", "location_id": wh.lot_stock_id.id, "barcode": "LOC-RAK-A1"})
    product = env["product.product"]
    coffee = product.create({"name": "Kopi Bubuk 250g", "is_storable": True, "barcode": "8991001000011"})
    sugar = product.create({"name": "Gula Pasir 1kg", "is_storable": True, "barcode": "8991001000028"})
    milk = product.create({"name": "Susu UHT", "is_storable": True, "tracking": "lot", "barcode": "8991001000035"})
    wh.in_type_id.barcode = "OP-WH-IN"
    supplier = env.ref("stock.stock_location_suppliers")
    stock = wh.lot_stock_id
    picking = env["stock.picking"].create(
        {
            "picking_type_id": wh.in_type_id.id,
            "location_id": supplier.id,
            "location_dest_id": stock.id,
            "move_ids": [
                (
                    0,
                    0,
                    {
                        "product_id": p.id,
                        "product_uom_qty": q,
                        "location_id": supplier.id,
                        "location_dest_id": stock.id,
                    },
                )
                for p, q in ((coffee, 3), (milk, 2))
            ],
        }
    )
    picking.action_confirm()
    picking.action_assign()
    env["stock.quant"]._update_available_quantity(sugar, shelf, 7)
    env.cr.commit()
    print("PICKING", picking.name)


main(env)  # noqa: F821 - `env` is provided by odoo shell
