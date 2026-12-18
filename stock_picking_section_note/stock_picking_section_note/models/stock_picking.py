# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from collections import defaultdict

from odoo import api, models
from odoo.tools import float_compare
from odoo.tools.misc import format_date
from odoo.tools.translate import get_translation


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _has_display_move(self):
        self.ensure_one()
        return any(move.display_type for move in self.move_ids)

    # Availability ----------------------------------------------------------

    def _compute_products_availability(self):
        """Stock compares every move with ``move.product_id.uom_id.rounding``,
        which is 0.0 without a product: ``float_compare`` then raises
        "precision_rounding must be positive". The value cannot be filtered
        before the core loop, so the transfers with sections or notes get the
        same computation on their product moves only.
        """
        with_display = self.filtered(lambda picking: picking._has_display_move())
        super(StockPicking, self - with_display)._compute_products_availability()
        if not with_display:
            return

        def term(source, *args):
            # The texts are the ones of stock, translated by stock.
            return get_translation("stock", self.env.lang or "en_US", source, args)

        pickings = with_display.filtered(
            lambda picking: picking.state in ("waiting", "confirmed", "assigned")
            and picking.picking_type_code == "outgoing"
        )
        pickings.products_availability_state = "available"
        pickings.products_availability = term("Available")
        others = with_display - pickings
        others.products_availability = False
        others.products_availability_state = False

        all_moves = pickings.move_ids._without_display()
        all_moves._fields["forecast_availability"].compute_value(all_moves)
        for picking in pickings:
            moves = picking.move_ids._without_display()
            if any(
                float_compare(
                    move.forecast_availability,
                    0 if move.state == "draft" else move.product_qty,
                    precision_rounding=move.product_id.uom_id.rounding,
                )
                == -1
                for move in moves
            ):
                picking.products_availability = term("Not Available")
                picking.products_availability_state = "late"
            else:
                forecast_date = max(
                    moves.filtered("forecast_expected_date").mapped("forecast_expected_date"),
                    default=False,
                )
                if forecast_date:
                    picking.products_availability = term(
                        "Exp %s", format_date(self.env, forecast_date)
                    )
                    picking.products_availability_state = (
                        "late"
                        if picking.scheduled_date and picking.scheduled_date < forecast_date
                        else "expected"
                    )

    def _compute_has_tracking(self):
        """A move without product has ``has_tracking = False``, which stock reads
        as "tracked" (``!= 'none'``)."""
        result = super()._compute_has_tracking()
        for picking in self.filtered(lambda picking: picking.has_tracking):
            if picking._has_display_move():
                picking.has_tracking = any(
                    move.has_tracking != "none" for move in picking.move_ids._without_display()
                )
        return result

    def _compute_show_check_availability(self):
        """Sections and notes are never picked: they must not keep the "Check
        availability" button when every product is already picked."""
        result = super()._compute_show_check_availability()
        for picking in self.filtered("show_check_availability"):
            products = picking.move_ids._without_display()
            if picking._has_display_move() and products and all(
                move.picked for move in products
            ):
                picking.show_check_availability = False
        return result

    # State -----------------------------------------------------------------

    def _compute_state(self):
        """Sections and notes are cancelled moves: keep them out of the state.

        The stock computation only changes in two cases when they are present:
        a transfer with nothing but sections would look cancelled, and a done
        transfer whose done moves are all scrapped would look cancelled too.
        """
        result = super()._compute_state()
        for picking in self:
            display = picking.move_ids.filtered("display_type")
            if not display or picking.state != "cancel":
                continue
            real = picking.move_ids - display
            if not real:
                picking.state = "draft"
            elif not all(move.state == "cancel" for move in real) and not any(
                move.state == "cancel" and not move.scrapped for move in real
            ):
                picking.state = "done"
        return result

    def action_cancel(self):
        result = super().action_cancel()
        # Stock only forces the state of transfers without moves; one with
        # nothing but sections and notes would stay in draft.
        self.filtered(
            lambda picking: picking.move_ids and not picking.move_ids._without_display()
        ).state = "cancel"
        return result

    # Structure -------------------------------------------------------------

    @api.model
    def _group_display_moves(self, moves):
        """Split moves, in their order, into groups that start with a section.

        The first group holds what comes before the first section (top notes and
        products). Each group is ``{"moves": stock.move, "is_top": bool}``.
        """
        Move = self.env["stock.move"]
        groups = [{"moves": Move, "is_top": True}]
        for move in moves.sorted(lambda m: (m.sequence, m.id)):
            if move.display_type == "line_section":
                groups.append({"moves": Move, "is_top": False})
            groups[-1]["moves"] |= move
        return [group for group in groups if group["moves"]]

    def _prepare_display_move_vals(self, display_type, name, sequence=10):
        self.ensure_one()
        return {
            "picking_id": self.id,
            "display_type": display_type,
            "name": name,
            "sequence": sequence,
            "company_id": self.company_id.id,
            "location_id": self.location_id.id,
            "location_dest_id": self.location_dest_id.id,
            "picking_type_id": self.picking_type_id.id,
            "partner_id": self.partner_id.id,
            "date": self.scheduled_date,
        }

    # Backorders ------------------------------------------------------------

    def _create_backorder(self, backorder_moves=None):
        if backorder_moves:
            # "Split" passes every move with no quantity, sections and notes
            # included: they would all leave the original transfer. They are
            # copied below, by product, like for any backorder.
            products = backorder_moves._without_display()
            if not products:
                return self.browse()
            backorder_moves = products
        backorders = super()._create_backorder(backorder_moves=backorder_moves)
        for backorder in backorders:
            backorder.backorder_id._copy_display_moves_to(backorder)
        return backorders

    def _copy_display_moves_to(self, target):
        """Give a backorder the sections and notes of the products it received.

        The original transfer keeps them too, for what it already delivered.
        """
        self.ensure_one()
        if not self.move_ids.filtered("display_type"):
            return
        target_products = target.move_ids.filtered(lambda move: not move.display_type)
        for group in self._group_display_moves(self.move_ids | target_products):
            products = group["moves"].filtered(lambda move: not move.display_type)
            if group["is_top"] and target_products or products & target_products:
                for move in group["moves"].filtered("display_type"):
                    move.copy({"picking_id": target.id})

    # Delivery slip ---------------------------------------------------------

    def _has_display_moves_to_print(self):
        """Sections and notes replace the per-package layout of done slips."""
        self.ensure_one()
        return bool(self.move_ids.filtered("display_type")) and not self.has_packages

    def _get_delivery_slip_rows(self, done=False):
        """Moves to print, in order, with the sections and notes they belong to.

        A section (and its notes) prints only when one of its products prints;
        the notes before the first section print whenever anything prints.
        """
        self.ensure_one()
        Move = self.env["stock.move"]

        def printable(move):
            return bool(move.move_line_ids) if done else bool(move.product_uom_qty)

        products = self.move_ids.filtered(lambda move: not move.display_type)
        if not any(printable(move) for move in products):
            return Move
        rows = Move
        for group in self._group_display_moves(self.move_ids):
            printed = group["moves"].filtered(
                lambda move: move.display_type or printable(move)
            )
            if group["is_top"] or printed.filtered(lambda move: not move.display_type):
                rows |= printed
        return rows

    # Mirror the sections of an order (used by the sale and purchase bridges) -

    @api.model
    def _split_source_groups(self, source_lines):
        groups = [[]]
        for line in source_lines:
            if line.display_type == "line_section" and groups[-1]:
                groups.append([])
            groups[-1].append(line)
        return [group for group in groups if group]

    def _sync_display_moves(
        self, source_lines, link_field, source_line_of_move, note_text_of_line=None
    ):
        """Mirror the sections and notes of one order in its open transfers.

        :param source_lines: lines of a single order in their display order
            (sections, notes and products), e.g. ``sale.order.order_line``.
        :param link_field: stock.move Many2one that points to the order's
            section or note line.
        :param source_line_of_move: callable returning the order line of a
            product move (or an empty recordset).
        :param note_text_of_line: optional callable returning, for an order line
            that is not a section or note, the text to show in its place as a
            note (e.g. a line typed freely, which moves no stock), or ``""``.

        A section is copied with its notes when the transfer moves at least one
        product of that section; the notes before the first section are copied
        whenever the transfer moves a product of the order. Texts follow the
        order, lines removed from the order disappear, and the rows keep the
        order's sequence (see ``_follow_source_order``).
        """
        Move = self.env["stock.move"]
        # The one2many cache keeps creation order after a reordering in the same
        # transaction, so sort as the order shows its lines.
        source_lines = source_lines.sorted(lambda line: (line.sequence, line.id))
        for picking in self.filtered(lambda p: p.state not in ("done", "cancel")):
            linked = defaultdict(lambda: Move)
            for move in picking.move_ids.filtered(lambda m: m.display_type and m[link_field]):
                linked[move[link_field].id] |= move
            moves_by_line = defaultdict(lambda: Move)
            for move in picking.move_ids.filtered(
                lambda m: not m.display_type and m.state != "cancel"
            ):
                line = source_line_of_move(move)
                if line:
                    moves_by_line[line.id] |= move

            plan, wanted = Move, set()
            for index, group in enumerate(self._split_source_groups(source_lines)):
                has_products = any(
                    moves_by_line.get(line.id) for line in group if not line.display_type
                )
                is_top = index == 0 and group[0].display_type != "line_section"
                if not (has_products or (is_top and moves_by_line)):
                    continue
                for line in group:
                    display_type, text = line.display_type, line.name
                    if not display_type:
                        product_moves = moves_by_line.get(line.id, Move)
                        text = not product_moves and note_text_of_line and note_text_of_line(line)
                        if not text:
                            plan |= product_moves
                            continue
                        display_type = "line_note"
                    wanted.add(line.id)
                    display = linked.get(line.id, Move)[:1]
                    if not display:
                        vals = picking._prepare_display_move_vals(display_type, text)
                        vals[link_field] = line.id
                        display = Move.create(vals)
                    elif display.name != text:
                        display.name = text
                    plan |= display

            stale = Move
            for line_id, moves in linked.items():
                stale |= moves if line_id not in wanted else moves[1:]
            if stale:
                stale._unlink_display_moves()
            if wanted:
                picking._follow_source_order(plan)

    def _follow_source_order(self, plan):
        """Show the moves of ``plan`` in its order, the other moves after them.

        Moves added to a confirmed order arrive with the sequence of their order
        line, which does not fit a renumbered transfer (a line added at the end
        of the order would show at the top), and a reordered order changes the
        plan. So the transfer is renumbered whenever its rows are not in the
        order of ``plan``; moves that are not in the plan keep their place
        otherwise.
        """
        self.ensure_one()
        plan_ids = set(plan.ids)
        current = self.move_ids.sorted(lambda move: (move.sequence, move.id))
        if [move.id for move in current if move.id in plan_ids] == plan.ids:
            return
        for position, move in enumerate(plan | (current - plan), start=1):
            if move.sequence != position * 10:
                move.sequence = position * 10
