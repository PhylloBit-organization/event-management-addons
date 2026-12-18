/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { useEffect } from "@odoo/owl";
import { registry } from "@web/core/registry";
import {
    MovesListRenderer,
    StockMoveX2ManyField,
    stockMoveX2ManyField,
} from "@stock/views/picking_form/stock_move_one2many";

const DISPLAY_TYPES = ["line_section", "line_note"];
const TITLE_FIELD = "name";

/**
 * The stock moves list of a transfer, where sections and notes are one cell
 * (their text) spanning the whole row, like on sales orders. Everything else
 * (detailed operations button, column widths, opening moves) stays from stock.
 */
export class SectionMovesListRenderer extends MovesListRenderer {
    setup() {
        super.setup();
        // The text column is not among the visible ones, so the list cannot
        // focus it by itself when a section or note is added.
        useEffect(
            (editedRecord) => {
                if (editedRecord && editedRecord.isNew && this.isDisplayRow(editedRecord)) {
                    this.tableRef.el
                        ?.querySelector(
                            `.o_selected_row td[name='${TITLE_FIELD}'] :is(input, textarea)`
                        )
                        ?.focus();
                }
            },
            () => [this.editedRecord]
        );
    }

    isDisplayRow(record) {
        return DISPLAY_TYPES.includes(record.data.display_type);
    }

    getRowClass(record) {
        const classes = super.getRowClass(record);
        if (!this.isDisplayRow(record)) {
            return classes;
        }
        return `${classes} o_spsn_row o_is_${record.data.display_type}`;
    }

    getColumns(record) {
        const columns = super.getColumns(record);
        if (!this.isDisplayRow(record)) {
            return columns;
        }
        // The text column is hidden for products, so take it from all columns.
        const title = this.allColumns.find(
            (column) => column.type === "field" && column.name === TITLE_FIELD
        );
        if (!title) {
            return columns;
        }
        const handles = columns.filter((column) => column.widget === "handle");
        const colspan = Math.max(columns.length - handles.length, 1);
        // Stock declares the column with column_invisible="True", which also
        // hides its cells: show it again for sections and notes.
        return [
            ...handles,
            { ...title, colspan, invisible: "False", column_invisible: "False" },
        ];
    }
}

export class SectionStockMoveX2ManyField extends StockMoveX2ManyField {
    static components = {
        ...StockMoveX2ManyField.components,
        ListRenderer: SectionMovesListRenderer,
    };
}

export const sectionStockMoveX2ManyField = {
    ...stockMoveX2ManyField,
    component: SectionStockMoveX2ManyField,
    additionalClasses: [...(stockMoveX2ManyField.additionalClasses || []), "o_spsn_moves"],
};

registry.category("fields").add("stock_move_section_one2many", sectionStockMoveX2ManyField);
