# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import timedelta

from odoo import api, fields, models
from odoo.osv import expression
from odoo.tools import format_date

PAGE = 24
RECENT = 10
ACTIVITY_DAYS = 30


class ProductNfcTag(models.Model):
    """What the «NFC board» shows, always of the company in use."""

    _inherit = "product.nfc.tag"

    @api.model
    def nfc_board(self, kind="tagged", search="", category_id=False, offset=0):
        """Figures, products and last movements of the board, in one call.

        :param kind: tagged, bulk, missing (goods without a tag) or retired
        :param search: name, internal reference or serial number of a chip
        """
        products, total = self._nfc_board_products(kind, search, category_id, offset)
        return {
            "figures": self._nfc_board_figures(),
            "categories": self._nfc_board_categories(),
            "products": self._nfc_board_cards(products),
            "total": total,
            "page": PAGE,
            "recent": self._nfc_board_recent(),
        }

    @api.model
    def nfc_board_product(self, product_id):
        """The side panel: one product, with its tags and its last scans."""
        product = self.env["product.product"].search(
            [*self._nfc_board_goods(), ("id", "=", product_id)]
        )
        if not product:
            return False
        tags = self.with_context(active_test=False).search(
            [("product_id", "=", product.id)], order="active desc, written_on desc"
        )
        number = self.env["stock.move"]._nfc_number
        [card] = self._nfc_board_cards(product)
        return {
            **card,
            "template_id": product.product_tmpl_id.id,
            "on_hand": number(product.qty_available),
            "unit": product.uom_id.name,
            "problem": product.nfc_write_info()["message"],
            "can_edit": product.product_tmpl_id.has_access("write"),
            "tags": [
                {
                    "id": tag.id,
                    "serial": tag.serial,
                    "text": tag.text,
                    # The tag was written before the reference changed.
                    "is_old": tag.text != (product.default_code or tag.text),
                    "active": tag.active,
                    "written": self._nfc_board_day(tag.written_on),
                    "user": tag.user_id.name or "",
                    "retired": self._nfc_board_day(tag.retired_on),
                }
                for tag in tags
            ],
            "recent": self._nfc_board_scans([("product_id", "=", product.id)]),
        }

    @api.model
    def nfc_board_set_bulk(self, product_id, is_bulk):
        """Count the product in bulk or piece by piece, from the side panel."""
        product = self.env["product.product"].browse(product_id)
        product.product_tmpl_id.nfc_count_mode = "bulk" if is_bulk else "piece"
        return self.nfc_board_product(product_id)

    # What belongs to the board ----------------------------------------------

    @api.model
    def _nfc_board_company(self):
        return [("company_id", "in", [False, self.env.company.id])]

    @api.model
    def _nfc_board_goods(self):
        """Goods that can go in a transfer: the ones that can have a tag."""
        return [("type", "=", "consu"), *self._nfc_board_company()]

    @api.model
    def _nfc_board_missing(self):
        """Goods with stock control and no tag. Consumables do not need one."""
        return [
            *self._nfc_board_goods(),
            ("is_storable", "=", True),
            ("nfc_tag_ids", "=", False),
        ]

    @api.model
    def _nfc_board_figures(self):
        Product = self.env["product.product"]
        active = self._nfc_board_company()
        [(tagged,)] = self._read_group(active, [], ["product_id:count_distinct"])
        since = fields.Datetime.now() - timedelta(days=ACTIVITY_DAYS)
        return {
            "tagged": tagged,
            "tags": self.search_count(active),
            "bulk": Product.search_count(
                [*self._nfc_board_goods(), ("nfc_count_mode", "=", "bulk")]
            ),
            "missing": Product.search_count(self._nfc_board_missing()),
            "retired": self.search_count([*active, ("active", "=", False)]),
            "scans": self.env["stock.picking.nfc.scan"].search_count(
                [*self._nfc_board_live_scans(), ("create_date", ">=", since)]
            ),
        }

    @api.model
    def _nfc_board_categories(self):
        groups = self.env["product.product"]._read_group(
            self._nfc_board_goods(), ["categ_id"], ["__count"]
        )
        found = [
            {"id": category.id, "name": category.display_name, "count": count}
            for category, count in groups
            if category
        ]
        return sorted(found, key=lambda item: item["name"].lower())

    @api.model
    def _nfc_board_products(self, kind, search, category_id, offset):
        """:return: (products of the page, how many there are)"""
        Product = self.env["product.product"]
        domain = self._nfc_board_goods()
        if category_id:
            domain = [*domain, ("categ_id", "child_of", category_id)]
        search = (search or "").strip()
        if search:
            domain = expression.AND(
                [
                    domain,
                    expression.OR(
                        [
                            [("name", "ilike", search)],
                            [("default_code", "ilike", search)],
                            [("nfc_tag_ids.serial", "ilike", search)],
                        ]
                    ),
                ]
            )
        if kind in ("bulk", "missing"):
            extra = (
                [("nfc_count_mode", "=", "bulk")]
                if kind == "bulk"
                else self._nfc_board_missing()
            )
            domain = [*domain, *extra]
            products = Product.search(
                domain, limit=PAGE, offset=offset, order="default_code, name, id"
            )
            return products, Product.search_count(domain)
        tags = [
            *self._nfc_board_company(),
            ("active", "=", kind != "retired"),
            ("product_id", "any", domain),
        ]
        groups = self._read_group(
            tags,
            ["product_id"],
            ["written_on:max", "id:max"],
            order="written_on:max desc, id:max desc",
            limit=PAGE,
            offset=offset,
        )
        [(total,)] = self._read_group(tags, [], ["product_id:count_distinct"])
        return Product.union(*(product for product, _last, _tag in groups)), total

    # How it is told -----------------------------------------------------------

    @api.model
    def _nfc_board_cards(self, products):
        everything = self.with_context(active_test=False)
        groups = everything._read_group(
            [("product_id", "in", products.ids)],
            ["product_id", "active"],
            ["__count", "written_on:max"],
        )
        found = {
            (product.id, is_active): (count, last)
            for product, is_active, count, last in groups
        }
        result = []
        for product in products:
            count, last = found.get((product.id, True), (0, False))
            result.append(
                {
                    "id": product.id,
                    "name": product.with_context(
                        display_default_code=False
                    ).display_name,
                    "code": product.default_code or "",
                    "category": product.categ_id.name or "",
                    "image": f"/web/image/product.product/{product.id}/image_128",
                    "bulk": product._nfc_is_bulk(),
                    "count": count,
                    "retired_count": found.get((product.id, False), (0, False))[0],
                    "last": self._nfc_board_day(last),
                }
            )
        return result

    @api.model
    def _nfc_board_day(self, moment):
        if not moment:
            return ""
        return format_date(
            self.env,
            fields.Datetime.context_timestamp(self, moment),
            date_format="d MMM y",
        )

    @api.model
    def _nfc_board_live_scans(self):
        return [
            ("company_id", "=", self.env.company.id),
            ("undone", "=", False),
            ("main_scan_id", "=", False),
        ]

    @api.model
    def _nfc_board_scans(self, domain):
        number = self.env["stock.move"]._nfc_number
        scans = self.env["stock.picking.nfc.scan"].search(
            [*self._nfc_board_live_scans(), *domain], limit=RECENT
        )
        return [
            {
                "key": f"scan-{scan.id}",
                "kind": "scan",
                "at": fields.Datetime.to_string(scan.create_date),
                "day": self._nfc_board_day(scan.create_date),
                "product_id": scan.product_id.id,
                "name": scan.product_id.name,
                "quantity": number(scan._nfc_total()),
                "picking_id": scan.picking_id.id,
                "picking": scan.picking_id.name,
                "user": scan.user_id.name or "",
            }
            for scan in scans
        ]

    @api.model
    def _nfc_board_recent(self):
        """The last scans and the last tags written, together."""
        tags = self.search(
            self._nfc_board_company(), limit=RECENT, order="written_on desc, id desc"
        )
        written = [
            {
                "key": f"tag-{tag.id}",
                "kind": "tag",
                "at": fields.Datetime.to_string(tag.written_on),
                "day": self._nfc_board_day(tag.written_on),
                "product_id": tag.product_id.id,
                "name": tag.product_id.name,
                "user": tag.user_id.name or "",
            }
            for tag in tags
        ]
        everything = [*self._nfc_board_scans([]), *written]
        everything.sort(key=lambda item: item["at"], reverse=True)
        return everything[:RECENT]
