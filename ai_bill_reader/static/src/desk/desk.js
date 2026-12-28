/** @odoo-module **/
import { Component, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const SEARCH_MS = 300;
// In case the notice of the server does not arrive while bills are read.
const REFRESH_MS = 5000;

const isPdf = (file) => file.type === "application/pdf" || /\.pdf$/i.test(file.name);

const toBase64 = (file) =>
    new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result.split(",")[1] || "");
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
    });

/**
 * «Bill reader»: drop the PDFs of the vendor bills, see how each one was read
 * and check it beside its PDF. The bill is confirmed in Odoo, never here.
 */
export class BillReaderDesk extends Component {
    static template = "ai_bill_reader.Desk";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.bus = useService("bus_service");
        this.fileInput = useRef("file");
        this.keepLast = new KeepLast();
        this.dragDepth = 0;
        this.state = useState({
            data: null,
            kind: "",
            search: "",
            bill: null,
            isDragging: false,
            isSending: false,
            isBusy: false,
        });
        this.loadSoon = useDebounced(() => this.load(), SEARCH_MS);
        this.onRead = this.onRead.bind(this);
        this.bus.subscribe("ai_bill_reader/read", this.onRead);
        this.timer = setInterval(() => this.tick(), REFRESH_MS);
        onWillUnmount(() => {
            this.bus.unsubscribe("ai_bill_reader/read", this.onRead);
            clearInterval(this.timer);
        });
        onWillStart(async () => {
            await this.load();
            const billId = this.props.action?.params?.bill_id;
            if (billId) {
                await this.open(billId);
            }
        });
    }

    get data() {
        return this.state.data;
    }

    get tiles() {
        const { figures } = this.data;
        return [
            { kind: "review", value: figures.review, label: _t("To review"), icon: "fa-exclamation-circle" },
            { kind: "verified", value: figures.verified, label: _t("Checked, to confirm"), icon: "fa-check-circle" },
            { kind: "queued", value: figures.queued, label: _t("Being read"), icon: "fa-clock-o" },
            { kind: "posted", value: figures.posted, label: _t("Confirmed bills"), icon: "fa-archive" },
        ];
    }

    get heading() {
        const tile = this.tiles.find(({ kind }) => kind === this.state.kind);
        return tile ? tile.label : _t("Bills to confirm");
    }

    get hasMore() {
        return this.data.bills.length < this.data.total;
    }

    get emptyText() {
        if (this.state.search) {
            return _t("Nothing matches. Try the supplier or the number of the invoice.");
        }
        return {
            review: _t("Nothing to review."),
            verified: _t("No checked bills waiting."),
            queued: _t("No bill is being read."),
            posted: _t("No bill read here has been confirmed yet."),
        }[this.state.kind] || _t("No bills waiting. Drop a PDF above to start.");
    }

    tileClass({ kind }) {
        return {
            [`o_bill_desk_tone_${kind}`]: true,
            o_bill_desk_tile_on: kind === this.state.kind,
        };
    }

    // The list ----------------------------------------------------------------

    async load({ more = false } = {}) {
        const { kind, search } = this.state;
        const offset = more ? this.data.bills.length : 0;
        const data = await this.keepLast.add(
            this.orm.call("account.move", "ai_reader_desk", [], { kind, search, offset })
        );
        if (more) {
            data.bills = [...this.data.bills, ...data.bills];
        }
        this.state.data = data;
    }

    show(kind) {
        this.state.kind = this.state.kind === kind ? "" : kind;
        return this.load();
    }

    setSearch(text) {
        this.state.search = text;
        this.loadSoon();
    }

    tick() {
        if (this.data?.figures.queued && !document.hidden && !this.state.isBusy) {
            return this.refresh();
        }
    }

    onRead() {
        return this.refresh();
    }

    async refresh() {
        // «Show more» is kept: only the first page would come back.
        if (this.data.bills.length <= 24) {
            await this.load();
        }
        const { bill } = this.state;
        if (bill?.tone === "queued") {
            await this.open(bill.id);
        }
    }

    // The PDFs ----------------------------------------------------------------

    dragEnter(ev) {
        if (ev.dataTransfer?.types.includes("Files")) {
            this.dragDepth++;
            this.state.isDragging = true;
        }
    }

    dragLeave() {
        this.dragDepth = Math.max(0, this.dragDepth - 1);
        this.state.isDragging = this.dragDepth > 0;
    }

    drop(ev) {
        this.dragDepth = 0;
        this.state.isDragging = false;
        return this.send([...(ev.dataTransfer?.files || [])]);
    }

    async pick(ev) {
        const files = [...ev.target.files];
        ev.target.value = "";
        await this.send(files);
    }

    async send(files) {
        if (this.state.isSending || !files.length) {
            return;
        }
        const pdfs = files.filter(isPdf);
        if (pdfs.length < files.length) {
            this.notification.add(_t("Only PDF files are read. The others were left out."), {
                type: "warning",
            });
        }
        if (!pdfs.length) {
            return;
        }
        this.state.isSending = true;
        try {
            const ids = [];
            for (const file of pdfs) {
                const [id] = await this.orm.create("ir.attachment", [
                    { name: file.name, mimetype: "application/pdf", datas: await toBase64(file) },
                ]);
                ids.push(id);
            }
            const { electronic } = await this.orm.call("account.move", "ai_reader_desk_receive", [
                ids,
            ]);
            if (electronic) {
                this.notification.add(
                    _t("%s electronic invoice(s) filled with their own data: they are in Bills.", electronic),
                    { type: "info" }
                );
            }
            this.state.kind = "";
            this.state.search = "";
            this.state.bill = null;
        } finally {
            this.state.isSending = false;
            await this.load();
        }
    }

    // One bill ----------------------------------------------------------------

    async open(id) {
        this.state.bill = await this.orm.call("account.move", "ai_reader_desk_bill", [[id]]);
    }

    async close() {
        this.state.bill = null;
        await this.load();
    }

    get place() {
        return this.data.bills.findIndex(({ id }) => id === this.state.bill.id);
    }

    get nextBill() {
        return this.data.bills[this.place + 1];
    }

    get previousBill() {
        return this.place > 0 ? this.data.bills[this.place - 1] : undefined;
    }

    get pdfUrl() {
        const file = encodeURIComponent(`/web/content/${this.state.bill.pdf}`);
        return `/web/static/lib/pdfjs/web/viewer.html?file=${file}#pagemode=none&zoom=page-width`;
    }

    checkIcon(level) {
        return {
            error: "fa-times-circle",
            warning: "fa-exclamation-triangle",
            info: "fa-info-circle",
        }[level];
    }

    async change(method, args = []) {
        const { id } = this.state.bill;
        this.state.isBusy = true;
        try {
            const bill = await this.orm.call("account.move", method, [[id], ...args]);
            if (this.state.bill?.id === id) {
                this.state.bill = bill;
            }
        } finally {
            this.state.isBusy = false;
        }
        await this.load();
    }

    setLines(mode) {
        if (mode !== this.state.bill.line_mode) {
            return this.change("ai_reader_desk_switch", [mode]);
        }
    }

    readAgain() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Read again"),
            body: _t("The lines of the bill will be replaced by a new reading of the PDF."),
            confirmLabel: _t("Read again"),
            confirm: () => {
                this.change("ai_reader_desk_read");
            },
            cancel: () => {},
        });
    }

    openForm() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: this.state.bill.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openSettings() {
        return this.action.doAction("account.action_account_config");
    }
}

registry.category("actions").add("ai_bill_reader.desk", BillReaderDesk);
