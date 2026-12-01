from odoo import api, fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    return_to_origin_location = fields.Boolean(
        string="Return to original location",
        copy=False,
        index=True,
        help=(
            "Technical flag identifying a return move whose destination must "
            "remain the exact source location of the original detailed operation."
        ),
    )
    return_origin_location_id = fields.Many2one(
        comodel_name="stock.location",
        string="Original stock location",
        copy=False,
        check_company=True,
        index=True,
    )
    return_origin_move_line_id = fields.Many2one(
        comodel_name="stock.move.line",
        string="Original detailed operation",
        copy=False,
        check_company=True,
        index=True,
        ondelete="set null",
    )
    forced_return_lot_id = fields.Many2one(
        comodel_name="stock.lot",
        string="Original lot/serial number",
        copy=False,
        check_company=True,
        index=True,
    )
    forced_return_package_id = fields.Many2one(
        comodel_name="stock.quant.package",
        string="Source package for return",
        copy=False,
        check_company=True,
    )
    return_destination_package_id = fields.Many2one(
        comodel_name="stock.quant.package",
        string="Destination package for return",
        copy=False,
        check_company=True,
    )
    forced_return_owner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Owner for return",
        copy=False,
        check_company=True,
    )

    def _get_return_reservation_values(
        self, lot_id=None, package_id=None, owner_id=None
    ):
        self.ensure_one()
        if (
            self.return_to_origin_location
            and self.location_id.usage in ("internal", "transit")
        ):
            lot_id = lot_id or self.forced_return_lot_id
            package_id = package_id or self.forced_return_package_id
            owner_id = owner_id or self.forced_return_owner_id
        return lot_id, package_id, owner_id

    def _get_available_quantity(
        self,
        location_id,
        lot_id=None,
        package_id=None,
        owner_id=None,
        strict=False,
        allow_negative=False,
    ):
        lot_id, package_id, owner_id = self._get_return_reservation_values(
            lot_id=lot_id,
            package_id=package_id,
            owner_id=owner_id,
        )
        return super()._get_available_quantity(
            location_id,
            lot_id=lot_id,
            package_id=package_id,
            owner_id=owner_id,
            strict=strict,
            allow_negative=allow_negative,
        )

    def _update_reserved_quantity(
        self,
        need,
        location_id,
        lot_id=None,
        package_id=None,
        owner_id=None,
        strict=True,
    ):
        lot_id, package_id, owner_id = self._get_return_reservation_values(
            lot_id=lot_id,
            package_id=package_id,
            owner_id=owner_id,
        )
        return super()._update_reserved_quantity(
            need,
            location_id,
            lot_id=lot_id,
            package_id=package_id,
            owner_id=owner_id,
            strict=strict,
        )

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        fields_list = super()._prepare_merge_moves_distinct_fields()
        return fields_list + [
            "return_to_origin_location",
            "return_origin_location_id",
            "return_origin_move_line_id",
            "forced_return_lot_id",
            "forced_return_package_id",
            "return_destination_package_id",
            "forced_return_owner_id",
        ]
