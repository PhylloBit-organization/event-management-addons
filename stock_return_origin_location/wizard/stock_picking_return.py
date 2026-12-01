from odoo import _, api, Command, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_compare, float_is_zero


class StockReturnPickingLine(models.TransientModel):
    _inherit = "stock.return.picking.line"

    original_move_line_id = fields.Many2one(
        comodel_name="stock.move.line",
        string="Original detailed operation",
        readonly=True,
        check_company=True,
    )
    return_location_id = fields.Many2one(
        comodel_name="stock.location",
        string="Original shelf/location",
        readonly=True,
        # required=True,  <-- ELIMINA O COMENTA ESTA LÍNEA
        check_company=True,
    )
    original_lot_id = fields.Many2one(
        comodel_name="stock.lot",
        string="Lot/Serial Number",
        readonly=True,
        check_company=True,
    )
    source_package_id = fields.Many2one(
        comodel_name="stock.quant.package",
        string="Source Package",
        readonly=True,
        check_company=True,
    )
    destination_package_id = fields.Many2one(
        comodel_name="stock.quant.package",
        string="Original Package",
        readonly=True,
        check_company=True,
    )
    owner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Owner",
        readonly=True,
        check_company=True,
    )
    max_return_quantity = fields.Float(
        string="Available to Return",
        digits="Product Unit of Measure",
        readonly=True,
    )
    tracking = fields.Selection(
        related="product_id.tracking",
        readonly=True,
    )

    @api.constrains("quantity", "max_return_quantity")
    def _check_return_quantity(self):
        for line in self:
            if float_compare(
                line.quantity,
                line.max_return_quantity,
                precision_rounding=line.uom_id.rounding,
            ) > 0:
                raise ValidationError(
                    _(
                        "You cannot return %(quantity)s %(uom)s of "
                        "%(product)s from %(location)s. The maximum "
                        "available quantity is %(maximum)s %(uom)s.",
                        quantity=line.quantity,
                        maximum=line.max_return_quantity,
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                        location=line.return_location_id.display_name,
                    )
                )

    def _prepare_move_default_values(self, new_picking):
        vals = super()._prepare_move_default_values(new_picking)

        if not self.original_move_line_id or not self.return_location_id:
            return vals

        original_line = self.original_move_line_id

        vals.update(
            {
                "location_id": original_line.location_dest_id.id,
                "location_dest_id": self.return_location_id.id,
                "return_to_origin_location": True,
                "return_origin_location_id": self.return_location_id.id,
                "return_origin_move_line_id": original_line.id,
                "forced_return_lot_id": self.original_lot_id.id,
                "forced_return_package_id": self.source_package_id.id,
                "return_destination_package_id": (
                    self.destination_package_id.id
                ),
                "forced_return_owner_id": self.owner_id.id,
            }
        )

        return vals


class StockReturnPicking(models.TransientModel):
    _inherit = "stock.return.picking"

    def _returned_move_quantity(self, returned_move):
        product_uom = returned_move.product_id.uom_id

        if returned_move.state == "done":
            quantity = returned_move.quantity
        else:
            quantity = returned_move.product_uom_qty

        return returned_move.product_uom._compute_quantity(
            quantity,
            product_uom,
            rounding_method="HALF-UP",
        )

    def _get_already_returned_quantity(self, original_move_line):
        """
        Calculates returned quantity matching the EXACT original move line (shelf/bin).
        """
        original_move = original_move_line.move_id

        # MODIFICACIÓN QUIRÚRGICA: Filtramos para que solo sume las devoluciones 
        # que salieron de esta línea exacta de operación.
        returned_moves = original_move.returned_move_ids.filtered(
            lambda move: move.state != "cancel" 
            and move.return_origin_move_line_id.id == original_move_line.id
        )

        return sum(
            self._returned_move_quantity(returned_move)
            for returned_move in returned_moves
        )

    def _get_returnable_quantity(self, original_move_line):
        original_quantity = original_move_line.quantity_product_uom

        already_returned = self._get_already_returned_quantity(
            original_move_line
        )

        return max(
            original_quantity - already_returned,
            0.0,
        )

    @api.depends("picking_id")
    def _compute_moves_locations(self):
        for wizard in self:
            if not wizard.picking_id:
                wizard.product_return_moves = [Command.clear()]
                continue

            if not wizard.picking_id._can_return():
                raise UserError(_("You may only return Done pickings."))

            commands = [Command.clear()]
            return_line_model = self.env["stock.return.picking.line"]
            line_fields = list(return_line_model._fields)
            default_values = return_line_model.default_get(line_fields)

            for move in wizard.picking_id.move_ids:
                if move.state == "cancel" or move.scrapped:
                    continue

                original_lines = move.move_line_ids.filtered(
                    lambda line: line.state == "done"
                    and not float_is_zero(
                        line.quantity_product_uom,
                        precision_rounding=line.product_id.uom_id.rounding,
                    )
                )

                for original_line in original_lines:
                    returnable_quantity = wizard._get_returnable_quantity(
                        original_line
                    )

                    if float_is_zero(
                        returnable_quantity,
                        precision_rounding=original_line.product_id.uom_id.rounding,
                    ):
                        continue

                    values = dict(default_values)

                    values.update(
                        {
                            "product_id": original_line.product_id.id,
                            "quantity": returnable_quantity, # <-- MODIFICADO AQUÍ
                            "move_id": move.id,
                            "uom_id": original_line.product_id.uom_id.id,
                            "original_move_line_id": original_line.id,
                            "return_location_id": original_line.location_id.id,
                            "original_lot_id": original_line.lot_id.id,
                            "source_package_id": (
                                original_line.result_package_id.id
                            ),
                            "destination_package_id": (
                                original_line.package_id.id
                            ),
                            "owner_id": original_line.owner_id.id,
                            "max_return_quantity": returnable_quantity,
                        }
                    )

                    commands.append(Command.create(values))

            if len(commands) == 1:
                raise UserError(
                    _(
                        "No products are available to return. All detailed "
                        "operations have already been returned or have zero "
                        "completed quantity."
                    )
                )

            wizard.product_return_moves = commands

    def _prepare_return_move_lines(self, return_picking):
        return_moves = return_picking.move_ids.filtered(
            lambda move: move.return_to_origin_location
        )

        for move in return_moves:
            destination = move.return_origin_location_id

            move.location_dest_id = destination

            if move.move_line_ids:
                move.move_line_ids.write(
                    {
                        "location_dest_id": destination.id
                    }
                )

            if move.return_destination_package_id:
                move.move_line_ids.write(
                    {
                        "result_package_id": (
                            move.return_destination_package_id.id
                        )
                    }
                )

            if move.forced_return_lot_id:
                wrong_lot_lines = move.move_line_ids.filtered(
                    lambda line: line.lot_id
                    and line.lot_id != move.forced_return_lot_id
                )

                if wrong_lot_lines:
                    raise UserError(
                        _(
                            "Odoo reserved a different lot/serial number for "
                            "%(product)s. Expected %(expected)s.",
                            product=move.product_id.display_name,
                            expected=move.forced_return_lot_id.display_name,
                        )
                    )

                empty_lot_lines = move.move_line_ids.filtered(
                    lambda line: not line.lot_id
                )

                if empty_lot_lines:
                    empty_lot_lines.write(
                        {
                            "lot_id": move.forced_return_lot_id.id
                        }
                    )

                if not move.move_line_ids:
                    self.env["stock.move.line"].create(
                        {
                            "move_id": move.id,
                            "picking_id": return_picking.id,
                            "company_id": move.company_id.id,
                            "product_id": move.product_id.id,
                            "product_uom_id": move.product_uom.id,
                            "location_id": move.location_id.id,
                            "location_dest_id": destination.id,
                            "lot_id": move.forced_return_lot_id.id,
                            "package_id": move.forced_return_package_id.id,
                            "result_package_id": (
                                move.return_destination_package_id.id
                            ),
                            "owner_id": move.forced_return_owner_id.id,
                            "quantity": 0.0,
                        }
                    )

    def _create_return(self):
        return_picking = super()._create_return()
        self._prepare_return_move_lines(return_picking)
        return_picking.action_assign()
        return return_picking

    def action_create_returns_all(self):
        self.ensure_one()

        for return_line in self.product_return_moves:
            return_line.quantity = return_line.max_return_quantity

        return self.action_create_returns()
