# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.tools import float_round, format_date

from ..tools.nfc_quantity import split_quantity
from ..tools.nfc_text import (
    clean_serial,
    clean_text,
    like_escape,
    name_key,
    name_pattern,
    split_code,
)

RECENT_SCANS = 6


class StockPicking(models.Model):
    _inherit = "stock.picking"

    nfc_scan_ids = fields.One2many(
        "stock.picking.nfc.scan", "picking_id", "NFC scans", readonly=True
    )
    nfc_scan_count = fields.Integer("NFC scans", compute="_compute_nfc_scan_count")

    @api.depends("nfc_scan_ids.undone")
    def _compute_nfc_scan_count(self):
        groups = self.env["stock.picking.nfc.scan"]._read_group(
            [
                ("picking_id", "in", self.ids),
                ("undone", "=", False),
                ("main_scan_id", "=", False),
            ],
            ["picking_id"],
            ["__count"],
        )
        counts = {picking.id: count for picking, count in groups}
        for picking in self:
            picking.nfc_scan_count = counts.get(picking.id, 0)

    def action_nfc_scans(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "stock_picking_nfc.action_stock_picking_nfc_scan"
        )
        action["domain"] = [("picking_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    # Calls from the «Scan NFC» dialog ------------------------------------

    def nfc_get_state(self):
        """Lines, progress and last scans of the transfer, for the dialog."""
        self.ensure_one()
        self.check_access("read")
        return self._nfc_state()

    def nfc_scan(self, text="", serial="", confirm="", quantity=0):
        """Count one tag in the transfer.

        :param text: text read on the tag (internal reference or name)
        :param serial: serial number of the chip, if the phone gives it
        :param confirm: "extra_product" or "extra_quantity" once the person
            accepted the question that a first call returned
        :param quantity: how many, for a product in bulk or a reference typed by
            hand. Without it, a product in bulk answers with the question
        :return: dict with "status" (ok, quantity, confirm, duplicate or error),
            "code", "title", "message" and the new "state" of the transfer
        """
        self.ensure_one()
        self.check_access("write")
        text = clean_text(text)
        serial = clean_serial(serial)
        if self.state in ("done", "cancel"):
            return self._nfc_result(
                "error",
                "closed",
                self.env._("This transfer is closed"),
                self.env._("It is done or cancelled: it can no longer be scanned."),
            )
        if not text and not serial:
            return self._nfc_empty_result()
        if serial:
            previous = self.nfc_scan_ids.filtered(
                lambda scan: scan.tag_serial == serial and not scan.undone
            )[:1]
            if previous and not previous.product_id._nfc_is_bulk():
                return self._nfc_result(
                    "duplicate",
                    "duplicate",
                    self.env._("This unit was already scanned"),
                    self.env._(
                        "Same tag (serial number %(serial)s). It is not counted again.",
                        serial=serial,
                    ),
                    previous.product_id,
                )
            retired = self._nfc_retired_tag(serial)
            if retired:
                return self._nfc_result(
                    "error",
                    "retired",
                    self.env._("This tag was retired"),
                    self.env._(
                        "It was retired on %(date)s (%(product)s). Write a new tag "
                        "for this piece, or restore this one in Inventory › "
                        "Products › NFC tags.",
                        date=format_date(
                            self.env,
                            fields.Datetime.context_timestamp(
                                self, retired.retired_on or retired.write_date
                            ),
                        ),
                        product=retired.product_id.display_name,
                    ),
                    retired.product_id,
                )
        product, problem = self._nfc_find_product(text, serial)
        if problem == "unknown" and not text:
            return self._nfc_empty_result()
        if problem == "unknown":
            return self._nfc_result(
                "error",
                "unknown",
                self.env._("Tag not recognised"),
                self.env._(
                    "Read “%(text)s”. No product has that reference or that name.",
                    text=text,
                ),
            )
        if problem == "ambiguous":
            return self._nfc_result(
                "error",
                "ambiguous",
                self.env._("Several products match"),
                self.env._(
                    "“%(text)s” matches %(products)s. "
                    "Write the internal reference on the tag.",
                    text=text,
                    products=", ".join(product[:5].mapped("display_name")),
                ),
            )
        if product.type != "consu":
            return self._nfc_result(
                "error",
                "not_goods",
                self.env._("Not a product for transfers"),
                self.env._(
                    "%(product)s is a service or a combo: it does not go in transfers.",
                    product=product.display_name,
                ),
                product,
            )
        if product.tracking != "none":
            return self._nfc_result(
                "error",
                "tracked",
                self.env._("Product with lots or serial numbers"),
                self.env._(
                    "%(product)s is tracked by lot or serial number: "
                    "add it by hand in the transfer.",
                    product=product.display_name,
                ),
                product,
            )
        moves = self._nfc_moves().filtered(
            lambda move: move.product_id == product and move.state != "done"
        )
        is_bulk = product._nfc_is_bulk()
        if serial and not is_bulk:
            # The chip is one piece, whatever the person typed.
            quantity = 1.0
        quantity = float_round(
            quantity or 0.0, precision_rounding=product.uom_id.rounding
        )
        if quantity <= 0:
            if is_bulk:
                return self._nfc_ask_quantity(product, moves)
            quantity = 1.0
        if self.state == "draft":
            return self._nfc_scan_draft(product, moves, text, serial, confirm, quantity)
        return self._nfc_scan_picked(product, moves, text, serial, confirm, quantity)

    def nfc_undo(self, scan_id):
        """Undo one scan of this transfer (the dialog's undo arrow)."""
        self.ensure_one()
        self.check_access("write")
        scan = self.nfc_scan_ids.filtered(
            lambda line: line.id == scan_id and not line.undone
        )
        if not scan or self.state in ("done", "cancel"):
            return self._nfc_result(
                "error",
                "undo",
                self.env._("It can no longer be undone"),
                self.env._("The scan was already undone or the transfer is closed."),
            )
        number = self.env["stock.move"]._nfc_number(scan._nfc_total())
        scan._nfc_revert()
        return self._nfc_result(
            "undone",
            "undone",
            self.env._(
                "%(product)s −%(quantity)s",
                product=scan.product_id.name,
                quantity=number,
            ),
            self.env._("Scan undone: the tag can be scanned again."),
            scan.product_id,
        )

    # Counting ---------------------------------------------------------------

    def _nfc_scan_draft(self, product, moves, text, serial, confirm, quantity):
        """Draft transfer: what is counted raises the demand of the product's line."""
        move = moves[:1]
        if move:
            amount = self._nfc_unit(product, move.product_uom, quantity)
            move.product_uom_qty += amount
            scan = self._nfc_log(product, move, text, serial, amount, demand_added=True)
            return self._nfc_counted(product, move, scan)
        if self._nfc_has_order() and confirm != "extra_product":
            return self._nfc_ask_extra_product(product)
        move = self._nfc_new_move(product, quantity)
        scan = self._nfc_log(
            product, move, text, serial, quantity, added_line=True, demand_added=True
        )
        return self._nfc_counted(product, move, scan)

    def _nfc_scan_picked(self, product, moves, text, serial, confirm, quantity):
        """Transfer to prepare: what is counted is picked, up to the demand.

        A pile can fill several lines of the product (the same chairs for two
        parts of the event). Nothing is written before the questions are answered.
        """
        has_order = self._nfc_has_order()
        if not moves:
            if has_order and confirm != "extra_product":
                return self._nfc_ask_extra_product(product)
            move = self._nfc_new_move(product, quantity)
            amount = self._nfc_unit(product, move.product_uom, quantity)
            move._nfc_set_scanned(move._nfc_scanned() + amount)
            scan = self._nfc_log(
                product,
                move,
                text,
                serial,
                amount,
                added_line=True,
                demand_added=True,
                picked_added=True,
            )
            return self._nfc_counted(product, move, scan)
        takes, left = split_quantity(
            quantity,
            [move._nfc_missing() for move in moves],
            can_split=quantity > 1,
            tolerance=product.uom_id.rounding / 2,
        )
        if left and has_order and confirm != "extra_quantity":
            return self._nfc_ask_extra_quantity(product, moves, left)
        parts = [
            (move, take, False) for move, take in zip(moves, takes, strict=True) if take
        ]
        if left:
            # Made by hand in the warehouse: what is scanned is what goes.
            parts.append((moves[-1:], left, not has_order))
        scans = self.env["stock.picking.nfc.scan"]
        for move, take, raises_demand in parts:
            amount = self._nfc_unit(product, move.product_uom, take)
            scanned = move._nfc_scanned()
            if raises_demand:
                move.product_uom_qty += amount
            move._nfc_set_scanned(scanned + amount)
            scans += self._nfc_log(
                product,
                move,
                text,
                serial,
                amount,
                demand_added=raises_demand,
                picked_added=True,
                main_scan_id=scans[:1].id,
            )
        return self._nfc_counted(product, parts[-1][0], scans[:1])

    def _nfc_new_move(self, product, quantity):
        """Add the product to the transfer, as «Add a line» of the form does."""
        self.ensure_one()
        move = self.env["stock.move"].create(
            {
                "name": product.display_name,
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": quantity,
                "picking_id": self.id,
                "picking_type_id": self.picking_type_id.id,
                "location_id": self.location_id.id,
                "location_dest_id": self.location_dest_id.id,
                "partner_id": self.partner_id.id,
                "company_id": self.company_id.id,
                "date": self.scheduled_date or fields.Datetime.now(),
                "sequence": max(self.move_ids.mapped("sequence"), default=0) + 1,
                "description_picking": product._get_description(self.picking_type_id),
                # Added after the confirmation: Odoo confirms it with the transfer.
                "additional": self.state != "draft",
                "nfc_added": True,
            }
        )
        if self.state != "draft":
            self._autoconfirm_picking()
        # Confirming may merge the new line into another one of the product.
        return (
            move.exists()
            or self._nfc_moves().filtered(
                lambda line: line.product_id == product and line.state != "done"
            )[-1:]
        )

    def _nfc_unit(self, product, uom, quantity=1.0):
        """What was counted, in the unit of the line."""
        return product.uom_id._compute_quantity(
            quantity, uom, rounding_method="HALF-UP"
        )

    def _nfc_log(
        self,
        product,
        move,
        text,
        serial,
        quantity,
        added_line=False,
        demand_added=False,
        picked_added=False,
        main_scan_id=False,
    ):
        """Record the scan and what it changed, for duplicates and undo."""
        self.ensure_one()
        return self.env["stock.picking.nfc.scan"].create(
            {
                "picking_id": self.id,
                "move_id": move.id,
                "product_id": product.id,
                "tag_text": text,
                "tag_serial": serial or False,
                "quantity": quantity,
                "product_uom_id": move.product_uom.id,
                "progress": self._nfc_line_progress(move),
                "added_line": added_line,
                "demand_added": demand_added,
                "picked_added": picked_added,
                "main_scan_id": main_scan_id,
            }
        )

    def _nfc_line_progress(self, move):
        demand = move._nfc_number(move.product_uom_qty)
        if self.state == "draft":
            return demand
        return f"{move._nfc_number(move._nfc_scanned())} / {demand}"

    def _nfc_counted(self, product, move, scan):
        number = move._nfc_number
        moves = scan.part_ids.move_id | scan.move_id | move
        if self.state == "draft":
            message = self.env._(
                "%(quantity)s in the transfer",
                quantity=number(move.product_uom_qty),
            )
        else:
            done = number(sum(line._nfc_scanned() for line in moves))
            demand = number(sum(moves.mapped("product_uom_qty")))
            message = self.env._("%(done)s of %(demand)s", done=done, demand=demand)
            if len(moves) > 1:
                scan.progress = f"{done} / {demand}"
        if scan.added_line:
            message = self.env._("New line · %(message)s", message=message)
        return self._nfc_result(
            "ok",
            "counted",
            self.env._(
                "%(product)s +%(quantity)s",
                product=product.name,
                quantity=number(scan._nfc_total()),
            ),
            message,
            product,
            move,
        )

    # Finding the product --------------------------------------------------

    def _nfc_find_product(self, text, serial):
        """Product of a tag.

        Order: internal reference (also «[HIN-001] Name» as Odoo shows it), then
        a tag written from Odoo (by the serial number of its chip), then the
        exact name without minding case, accents or double spaces, so that
        the tags written by hand with the name keep working.

        :return: (products, problem) with problem "", "unknown" or
            "ambiguous" (then products holds the candidates)
        """
        self.ensure_one()
        Product = self.env["product.product"]
        allowed = [("company_id", "in", [False, self.company_id.id])]
        code, name = split_code(text)
        if text:
            found = Product.search(
                allowed + [("default_code", "=ilike", like_escape(code or text))]
            )
            if found:
                return self._nfc_pick_one(found)
        if serial:
            tag = self.env["product.nfc.tag"].search([("serial", "=", serial)], limit=1)
            found = (
                Product.search(allowed + [("id", "=", tag.product_id.id)])
                if tag
                else Product
            )
            if found:
                return found, ""
        name = name or text
        if name:
            key = name_key(name)
            candidates = Product.search(
                allowed + [("name", "=ilike", name_pattern(name))]
            )
            found = candidates.filtered(lambda product: name_key(product.name) == key)
            if found:
                return self._nfc_pick_one(found)
        return Product, "unknown"

    def _nfc_retired_tag(self, serial):
        """Tag written from Odoo and then retired (broken or lost)."""
        return (
            self.env["product.nfc.tag"]
            .with_context(active_test=False)
            .search([("serial", "=", serial), ("active", "=", False)], limit=1)
        )

    def _nfc_pick_one(self, products):
        if len(products) == 1:
            return products, ""
        in_transfer = products & self._nfc_moves().product_id
        if len(in_transfer) == 1:
            return in_transfer, ""
        return products, "ambiguous"

    # Order or not -------------------------------------------------------

    def _nfc_order_name(self):
        """Name of the sale or purchase order of the transfer (if those apps are in)."""
        self.ensure_one()
        for field_name in ("sale_id", "purchase_id"):
            if field_name in self._fields and self[field_name]:
                return self[field_name].display_name
        return ""

    def _nfc_has_order(self):
        """Whether the content of the transfer was planned elsewhere.

        A transfer from an order, a return, a replenishment or any other
        source document must not change without asking; one made by hand in
        the warehouse grows with each tag.
        """
        self.ensure_one()
        return bool(
            self._nfc_order_name() or self.origin or self.group_id or self.return_id
        )

    def _nfc_moves(self):
        """Product lines (section and note rows have no product)."""
        return self.move_ids.filtered(
            lambda move: move.product_id and move.state != "cancel"
        ).sorted(lambda move: (move.sequence, move.id))

    # Answers to the dialog ------------------------------------------------

    def _nfc_ask_extra_product(self, product):
        order = self._nfc_order_name()
        if order:
            title = self.env._("This product is not in the order")
            message = self.env._(
                "%(product)s is not in the order %(order)s. "
                "Add it to the transfer anyway?",
                product=product.display_name,
                order=order,
            )
        else:
            title = self.env._("This product is not in the transfer")
            message = self.env._(
                "%(product)s is not in this transfer. Add it anyway?",
                product=product.display_name,
            )
        return self._nfc_result("confirm", "extra_product", title, message, product)

    def _nfc_ask_quantity(self, product, moves):
        """Product in bulk: how many are there? What is missing comes proposed."""
        number = self.env["stock.move"]._nfc_number
        missing = 0.0
        if self.state != "draft":
            missing = sum(move._nfc_missing() for move in moves)
        missing = float_round(missing, precision_rounding=product.uom_id.rounding)
        if missing > 0:
            message = self.env._(
                "%(missing)s %(unit)s still to count.",
                missing=number(missing),
                unit=product.uom_id.name,
            )
        elif moves:
            demand = sum(
                move.product_uom._compute_quantity(
                    move.product_uom_qty, product.uom_id, round=False
                )
                for move in moves
            )
            message = self.env._(
                "The transfer already has %(quantity)s: type how many you add.",
                quantity=number(demand),
            )
        else:
            message = self.env._("Type how many there are.")
        return dict(
            self._nfc_result(
                "quantity",
                "quantity",
                self.env._("How many %(product)s?", product=product.name),
                message,
                product,
            ),
            suggested=missing,
            unit=product.uom_id.name,
        )

    def _nfc_ask_extra_quantity(self, product, moves, extra):
        number = moves[:1]._nfc_number
        demand = number(sum(moves.mapped("product_uom_qty")))
        if extra == 1 and all(move._nfc_missing() <= 0 for move in moves):
            message = self.env._(
                "%(product)s: the %(demand)s ordered are already scanned. "
                "Add one more?",
                product=product.display_name,
                demand=demand,
            )
        else:
            message = self.env._(
                "%(product)s: %(demand)s are ordered and this makes %(extra)s more. "
                "Count them anyway?",
                product=product.display_name,
                demand=demand,
                extra=number(extra),
            )
        return self._nfc_result(
            "confirm",
            "extra_quantity",
            self.env._("More units than ordered"),
            message,
            product,
        )

    def _nfc_empty_result(self):
        return self._nfc_result(
            "error",
            "empty",
            self.env._("Empty tag"),
            self.env._(
                "The tag holds no text. Write it from the product with “Write NFC tag”."
            ),
        )

    def _nfc_result(self, status, code, title, message, product=None, move=None):
        single = product if product and len(product) == 1 else None
        return {
            "status": status,
            "code": code,
            "title": title,
            "message": message,
            "product_id": single.id if single else False,
            "move_id": move.id if move else False,
            "state": self._nfc_state(),
        }

    def _nfc_state(self):
        """Everything the dialog shows, in one call."""
        self.ensure_one()
        number = self.env["stock.move"]._nfc_number
        draft = self.state == "draft"
        lines = []
        total_demand = total_scanned = 0.0
        complete = True
        for move in self._nfc_moves():
            demand = move.product_uom_qty
            scanned = demand if draft else move._nfc_scanned()
            progress = "done" if draft else move._nfc_progress_state(scanned, demand)
            total_demand += demand
            total_scanned += min(scanned, demand)
            complete = complete and progress in ("done", "over")
            lines.append(
                {
                    "move_id": move.id,
                    "product_id": move.product_id.id,
                    "name": move.product_id.with_context(
                        display_default_code=False
                    ).display_name,
                    "code": move.product_id.default_code or "",
                    "scanned": number(scanned),
                    "demand": number(demand),
                    "uom": move.product_uom.name,
                    "progress": progress,
                    "added": move.nfc_added,
                    "bulk": move.product_id._nfc_is_bulk(),
                }
            )
        recent = self.nfc_scan_ids.filtered(
            lambda scan: not scan.undone and not scan.main_scan_id
        )[:RECENT_SCANS]
        states = dict(self._fields["state"]._description_selection(self.env))
        return {
            "id": self.id,
            "name": self.name,
            "state": self.state,
            "state_label": states.get(self.state, ""),
            "draft": draft,
            "closed": self.state in ("done", "cancel"),
            "type": self.picking_type_id.name,
            "origin": self._nfc_order_name() or self.origin or "",
            "has_order": self._nfc_has_order(),
            "lines": lines,
            "total_scanned": number(total_scanned),
            "total_demand": number(total_demand),
            "percent": round(100 * total_scanned / total_demand) if total_demand else 0,
            "complete": bool(lines) and complete and not draft,
            "recent": [
                {
                    "id": scan.id,
                    "name": scan.product_id.name,
                    "quantity": number(scan._nfc_total()),
                    "progress": scan.progress,
                    "added_line": scan.added_line,
                }
                for scan in recent
            ],
        }
