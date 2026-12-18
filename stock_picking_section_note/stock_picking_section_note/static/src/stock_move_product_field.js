/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";
import { Many2OneField, many2OneField } from "@web/views/fields/many2one/many2one_field";

// «[AG120] Agua» -> «Agua»: transfers describe products by name, without code.
const CODE_PREFIX = /^\[[^\]]*\]\s*/;

/**
 * Product of a transfer line with its description below it, as on the order
 * line it comes from («Simulador 4 plazas» / «Pantalla y mando»). The
 * description is the move's own (``description_picking``) without the product
 * name, as the delivery slip prints it.
 */
export class MoveProductField extends Many2OneField {
    get extraLines() {
        return [...super.extraLines, ...this.descriptionLines];
    }

    get descriptionLines() {
        let text = (this.props.record.data.description_picking || "").trim();
        if (!text || !this.value) {
            return [];
        }
        const name = this.displayName;
        for (const prefix of new Set([name, name.replace(CODE_PREFIX, "")])) {
            if (text === prefix) {
                return [];
            }
            if (prefix && text.startsWith(`${prefix}\n`)) {
                text = text.slice(prefix.length);
                break;
            }
        }
        return text
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean);
    }
}

export const moveProductField = {
    ...many2OneField,
    component: MoveProductField,
    // The wrapper is named after the widget: keep the many2one look.
    additionalClasses: [...(many2OneField.additionalClasses || []), "o_field_many2one"],
};

registry.category("fields").add("stock_move_product_description", moveProductField);
