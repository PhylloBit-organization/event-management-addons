# Copyright 2026 Guiovany Abril
# License OPL-1 (see LICENSE file).
"""Keep the data of version 18.0.0.x, whose fields had other names or types."""

import logging

_logger = logging.getLogger(__name__)

RENAMED_COLUMNS = [
    # (table, old column, new column)
    ("recurring_invoices", "user", "user_id"),
    ("recurring_invoices", "subscription_id", "stripe_subscription_id"),
    ("stripe_invoices_scheduled", "invoice_id", "stripe_invoice_id"),
]


def _column_type(cr, table, column):
    cr.execute(
        """
        SELECT data_type
          FROM information_schema.columns
         WHERE table_name = %s AND column_name = %s
        """,
        (table, column),
    )
    row = cr.fetchone()
    return row and row[0]


def migrate(cr, version):
    if not version or not _column_type(cr, "recurring_invoices", "id"):
        return
    # «name» was the invoice (many2one); it becomes the reference (char).
    if _column_type(cr, "recurring_invoices", "name") == "integer" and not _column_type(
        cr, "recurring_invoices", "invoice_id"
    ):
        cr.execute('ALTER TABLE recurring_invoices RENAME COLUMN "name" TO invoice_id')
    for table, old, new in RENAMED_COLUMNS:
        if _column_type(cr, table, old) and not _column_type(cr, table, new):
            cr.execute(f'ALTER TABLE {table} RENAME COLUMN "{old}" TO {new}')
    # The foreign keys of the renamed columns are recreated by Odoo with the new
    # names and rules; drop the old ones.
    for constraint in ("recurring_invoices_name_fkey", "recurring_invoices_user_fkey"):
        cr.execute(f"ALTER TABLE recurring_invoices DROP CONSTRAINT IF EXISTS {constraint}")
    if _column_type(cr, "recurring_invoices", "frist_date") and not _column_type(
        cr, "recurring_invoices", "first_date"
    ):
        cr.execute("ALTER TABLE recurring_invoices ADD COLUMN first_date date")
        cr.execute("UPDATE recurring_invoices SET first_date = frist_date::date")
    if _column_type(cr, "recurring_invoices", "recurring_number") and not _column_type(
        cr, "recurring_invoices", "cycle_count"
    ):
        cr.execute("ALTER TABLE recurring_invoices ADD COLUMN cycle_count integer")
        cr.execute(
            """
            UPDATE recurring_invoices
               SET cycle_count = CASE
                       WHEN recurring_number ~ '^[0-9]+$' AND recurring_number::integer > 0
                       THEN recurring_number::integer
                       ELSE 1
                   END
            """
        )
    # Version 18.0.0.x created records archived by default.
    cr.execute("UPDATE recurring_invoices SET active = TRUE WHERE active IS NOT TRUE")
    _logger.info("cr_stripe_payment_recurring: columns of 18.0.0.x migrated")
