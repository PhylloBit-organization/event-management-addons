# Copyright 2026 Guiovany Abril
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Clean the sections and notes created by 18.0.1.0.0.

No column changes. Rows added to a confirmed transfer (by hand, from a sale or
purchase order, or in a backorder) were saved with ``additional = True``, which
makes every save of the transfer confirm it again and run the scheduler. Put
them back to the values they must always have.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute(
        """
        UPDATE stock_move
           SET additional = FALSE,
               picked = FALSE,
               state = 'cancel'
         WHERE display_type IS NOT NULL
           AND (additional OR picked OR state != 'cancel')
        """
    )
    _logger.info("stock_picking_section_note: %s section/note rows cleaned", cr.rowcount)
