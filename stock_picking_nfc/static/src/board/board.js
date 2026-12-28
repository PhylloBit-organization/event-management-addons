/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { Component, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { primeFeedback } from "../nfc";
import { NfcIcon } from "../nfc_icon/nfc_icon";
import { NfcWriteDialog } from "../write_dialog/write_dialog";

const SEARCH_MS = 300;

/**
 * «NFC board»: which equipment has its tag, which one lacks it and what has
 * been scanned lately. Each figure filters the products, and a product opens
 * a side panel with its tags.
 */
export class NfcBoard extends Component {
    static template = "stock_picking_nfc.Board";
    static components = { NfcIcon };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.keepLast = new KeepLast();
        this.state = useState({
            data: null,
            kind: "tagged",
            search: "",
            categoryId: 0,
            loading: false,
            product: null,
        });
        this.loadSoon = useDebounced(() => this.load(), SEARCH_MS);
        onWillStart(() => this.load());
    }

    get data() {
        return this.state.data;
    }

    /** The figures of the top: the first four also filter the products. */
    get tiles() {
        const { figures } = this.data;
        return [
            { kind: "tagged", value: figures.tagged, label: _t("Products with a tag"), icon: "fa-cube" },
            { kind: "missing", value: figures.missing, label: _t("Without a tag"), icon: "fa-exclamation-circle" },
            { kind: "bulk", value: figures.bulk, label: _t("Counted in bulk"), icon: "fa-cubes" },
            { kind: "retired", value: figures.retired, label: _t("Retired tags"), icon: "fa-ban" },
        ];
    }

    get heading() {
        return this.tiles.find(({ kind }) => kind === this.state.kind).label;
    }

    get hasMore() {
        return this.data.products.length < this.data.total;
    }

    get emptyText() {
        if (this.state.search || this.state.categoryId) {
            return _t("Nothing matches. Try other words or another category.");
        }
        return {
            tagged: _t("No tag written yet. Open a product on an Android phone and tap «Write NFC tag»."),
            missing: _t("All your equipment has its tag."),
            bulk: _t("No product is counted in bulk. Open one here and mark it: one tag for the whole pile."),
            retired: _t("No retired tags."),
        }[this.state.kind];
    }

    async load({ more = false } = {}) {
        this.state.loading = true;
        const { kind, search, categoryId } = this.state;
        const offset = more ? this.data.products.length : 0;
        try {
            const data = await this.keepLast.add(
                this.orm.call("product.nfc.tag", "nfc_board", [], {
                    kind,
                    search,
                    category_id: categoryId || false,
                    offset,
                })
            );
            if (more) {
                data.products = [...this.data.products, ...data.products];
            }
            this.state.data = data;
        } finally {
            this.state.loading = false;
        }
    }

    show(kind) {
        this.state.kind = kind;
        this.load();
    }

    tileClass({ kind }) {
        return {
            [`o_nfc_board_tile_${kind}`]: true,
            o_nfc_board_tile_on: kind === this.state.kind,
        };
    }

    setSearch(text) {
        this.state.search = text;
        this.loadSoon();
    }

    setCategory(ev) {
        this.state.categoryId = Number(ev.target.value);
        this.load();
    }

    // The side panel ------------------------------------------------------

    async openProduct(id) {
        this.state.product = await this.orm.call("product.nfc.tag", "nfc_board_product", [id]);
    }

    closeProduct() {
        this.state.product = null;
    }

    async refreshProduct() {
        const { product } = this.state;
        await Promise.all([this.load(), product && this.openProduct(product.id)]);
    }

    async setBulk(ev) {
        const { id } = this.state.product;
        const isBulk = ev.target.checked;
        this.state.product = await this.orm.call("product.nfc.tag", "nfc_board_set_bulk", [
            id,
            isBulk,
        ]);
        await this.load();
    }

    async toggleTag(tag) {
        const method = tag.active ? "action_nfc_retire" : "action_nfc_restore";
        await this.orm.call("product.nfc.tag", method, [[tag.id]]);
        await this.refreshProduct();
    }

    write() {
        primeFeedback();
        this.dialog.add(
            NfcWriteDialog,
            { resModel: "product.product", resId: this.state.product.id },
            { onClose: () => this.refreshProduct() }
        );
    }

    // To the rest of Odoo ---------------------------------------------------

    openForm() {
        return this.openRecord("product.product", this.state.product.id);
    }

    openRecent(item) {
        if (item.kind === "scan") {
            return this.openRecord("stock.picking", item.picking_id);
        }
        return this.openProduct(item.product_id);
    }

    openRecord(resModel, resId) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openTags() {
        return this.action.doAction("stock_picking_nfc.action_product_nfc_tag");
    }

    tagsText(card) {
        return card.count === 1 ? _t("1 tag") : _t("%s tags", card.count);
    }
}

registry.category("actions").add("stock_picking_nfc.board", NfcBoard);
