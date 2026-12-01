from odoo import api, models
from odoo.exceptions import ValidationError


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    @api.onchange(
        "result_package_id",
        "product_id",
        "product_uom_id",
        "quantity",
    )
    def _onchange_putaway_location(self):
        if (
            self.move_id.return_to_origin_location
            and self.move_id.return_origin_location_id
        ):
            self.location_dest_id = self.move_id.return_origin_location_id
            return
        return super()._onchange_putaway_location()

    def _apply_putaway_strategy(self):
        protected_lines = self.filtered(
            lambda line: line.move_id.return_to_origin_location
        )
        normal_lines = self - protected_lines
        if normal_lines:
            super(StockMoveLine, normal_lines)._apply_putaway_strategy()

        for line in protected_lines:
            if line.move_id.return_origin_location_id:
                line.location_dest_id = line.move_id.return_origin_location_id

    @api.constrains("move_id", "location_dest_id")
    def _check_return_origin_location(self):
        for line in self:
            move = line.move_id
            if (
                move.return_to_origin_location
                and move.return_origin_location_id
                and line.location_dest_id != move.return_origin_location_id
            ):
                raise ValidationError(
                    "La ubicación de destino de esta devolución debe ser la "
                    "ubicación original: %s."
                    % move.return_origin_location_id.display_name
                )
