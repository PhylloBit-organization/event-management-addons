import { find, frontDialog, hasValue, isSafe, isVisible, mainButton } from "./dom";
import { writtenIn } from "./form_filler";
import { domainIn, fieldsOf, formIn } from "./open_form";

/**
 * The screen as data: its name, its buttons, its tabs and its fields, with the
 * selector of each one. The tour of any screen is made with it, and it is the only
 * thing of the page that the AI gets by itself: labels, and what the assistant has
 * written there; never what somebody else has.
 */

const FORM = ".o_form_view";
/** The types of view, by their element. */
export const VIEWS = {
    form: FORM,
    list: ".o_list_view",
    kanban: ".o_kanban_view",
    calendar: ".o_calendar_view",
    pivot: ".o_pivot_view",
    graph: ".o_graph_view",
    activity: ".o_activity_view",
};
/** The button that starts a record from scratch, in each type of view. */
export const NEW = [
    ".o_list_button_add",
    ".o-kanban-button-new",
    ".o-calendar-button-new",
    ".o_form_button_create",
];
/** The parts that only some screens have, in the order in which they are explained. */
const REGIONS = [
    ["side", ".o_search_panel, .o_dashboard_tabs, .o_dashboard_tabs_mobile"],
    ["days", ".o_calendar_header"],
    ["agenda", ".o_calendar_widget"],
    ["calendars", ".o_calendar_sidebar"],
    ["channels", ".o-mail-DiscussSidebar"],
    ["messages", ".o-mail-Discuss-content .o-mail-Thread"],
    ["write", ".o-mail-Discuss-content .o-mail-Composer"],
    ["sections", ".o_setting_container .settings_tab"],
];
/** The home of the Phyllobit theme. */
const HOME = ".o_phyllobit_home";
const HOME_REGIONS = [
    ["apps", ".o_phyllobit_home_apps"],
    ["home_search", ".o_phyllobit_home_search_input"],
    ["summary", ".o_phyllobit_home_widgets, .o_phyllobit_side_card"],
    ["home_customize", ".o_phyllobit_home_customize_btn"],
];
/** On a phone, the buttons of a form are inside this menu. */
const BAR_ON_PHONE = ".o_form_view .o_cp_action_menus button:has(> .fa-cog)";
const RECORDS = {
    list: ".o_data_row",
    kanban: ".o_kanban_record:not(.o_kanban_ghost)",
};
const MAX_FIELDS = 45;
const MAX_IN_TABS = 60;

const clean = (text) =>
    String(text ?? "")
        .replace(/\s+/g, " ")
        .trim();

/** The name of a button or of a tab, as the user reads it. */
export function nameOf(el) {
    const own = clean(el.innerText);
    if (/\p{L}/u.test(own)) {
        return own;
    }
    const titled = el.querySelector("[title]");
    return clean(
        el.dataset.tooltip || el.getAttribute("aria-label") || el.title || titled?.title || ""
    );
}

const visible = (root, selector) => [...root.querySelectorAll(selector)].filter(isVisible);

/** What a search says without what the user has written in it: «Vendor: Smith» → «Vendor». */
function facetName(el) {
    const label = clean(el.querySelector(".o_searchview_facet_label")?.innerText);
    return label || clean(el.innerText);
}

/**
 * The label of a field: the one tied to it, or the one of the cell beside it. The ones
 * that it has inside are the names of its options.
 */
export function labelOf(field) {
    const id = field.querySelector("[id]")?.id;
    const labels = id ? [...document.querySelectorAll(`label[for="${CSS.escape(id)}"]`)] : [];
    const tied = labels.find((label) => !field.contains(label));
    const beside = field.closest(".o_cell")?.previousElementSibling;
    const label = tied || beside?.querySelector("label.o_form_label");
    if (!label) {
        return "";
    }
    const copy = label.cloneNode(true);
    copy.querySelectorAll("sup").forEach((mark) => mark.remove());
    return clean(copy.textContent);
}

export class ScreenReader {
    constructor({ action, orm, ui }) {
        this.action = action;
        this.orm = orm;
        this.ui = ui;
        this.fields = new Map();
    }

    /** Names and helps of the fields of a model, asked once (as the user). */
    loadFields(model) {
        if (!this.fields.has(model)) {
            const asked = this.orm.silent
                .call(model, "fields_get", [], { attributes: ["string", "help", "type"] })
                .catch(() => ({}));
            this.fields.set(model, asked);
        }
        return this.fields.get(model);
    }

    /**
     * @returns {Promise<Object>} {model, view, title, place, isNew, resId, domain, dialog,
     *   parts, form}, and each part {ref, kind, label, help, selector, …}: see the kinds
     *   below. In a record the title is its name, and the place the one of its menu. A
     *   field of a closed tab has its {label, selector} in «tab»: it is not on the screen
     *   until the tab is opened. The form is the one of Odoo: it does not leave the page
     */
    async read() {
        const home = !frontDialog() && document.querySelector(HOME);
        if (home) {
            return this.number(this.readHome(home));
        }
        const dialog = frontDialog();
        const root = dialog || document.querySelector(".o_action_manager") || document.body;
        const { action, props } = this.action.currentController || { action: {} };
        const view =
            Object.keys(VIEWS).find((type) => visible(root, VIEWS[type]).length) ||
            (dialog ? "" : props?.type || "");
        const form = view === "form" ? formIn(root) : null;
        const record = form?.model.root;
        // In a dialog the model is another one, and only its form knows it.
        const model = record?.resModel || (dialog ? "" : action.res_model || "");
        const inside = dialog ? ".modal " : "";
        const screen = {
            model,
            view,
            title: this.titleOf(root, dialog, action),
            place: clean(action.display_name || action.name),
            isNew: Boolean(record?.isNew),
            resId: record?.resId || 0,
            domain: model && view !== "form" ? domainIn(root) : [],
            dialog: Boolean(dialog),
            parts: [],
            form,
        };
        const fields = model && view === "form" ? await this.loadFields(model) : {};
        const own = new Map(form ? fieldsOf(form).map((field) => [field.name, field]) : []);
        const context = { root, inside, view, fields, own, record, parts: screen.parts };
        this.readControls(context);
        this.readRegions(context, REGIONS);
        if (view === "form") {
            this.readForm(context);
        } else {
            this.readRecords(context);
        }
        if (dialog) {
            const finish = mainButton(dialog);
            this.add(context, "finish", finish, ".modal .modal-footer .btn-primary");
        }
        return this.number(screen);
    }

    number(screen) {
        screen.parts.forEach((part, index) => {
            part.ref = `p${index + 1}`;
        });
        return screen;
    }

    readHome(root) {
        const title = clean(document.querySelector(".o_phyllobit_home_brand")?.innerText);
        const parts = [];
        this.readRegions({ root, parts }, HOME_REGIONS);
        const place = { model: "", view: "home", title, place: title, domain: [] };
        return { ...place, isNew: false, resId: 0, dialog: false, parts, form: null };
    }

    readRegions(context, regions) {
        for (const [kind, selector] of regions) {
            this.add(context, kind, visible(context.root, selector)[0], selector, { label: "" });
        }
    }

    titleOf(root, dialog, action) {
        const el = dialog
            ? dialog.querySelector(".modal-title")
            : root.querySelector(".o_last_breadcrumb_item");
        return clean(el?.innerText) || clean(action.display_name || action.name);
    }

    // kinds: new, search, facet, grouped, filters, views, button, link (it opens something
    // related), folded (the menu with the buttons, on a phone), status, field, tab, record,
    // total, measures, chatter, finish (the main button of a dialog), and the ones of REGIONS

    add({ parts }, kind, el, selector, more = {}) {
        if (!el || !find([selector])) {
            return;
        }
        parts.push({
            kind,
            label: nameOf(el),
            help: "",
            selector,
            // What the frog never presses
            write: ["button", "link"].includes(kind) && !isSafe(el),
            ...more,
        });
    }

    readControls(context) {
        const { root, inside } = context;
        const first = (selector) => visible(root, selector)[0];
        const newButton = first(NEW.join(","));
        if (newButton) {
            const selector = NEW.find((candidate) => newButton.matches(candidate));
            this.add(context, "new", newButton, inside + selector);
        }
        for (const el of visible(root, ".o_control_panel_main_buttons button[name]")) {
            this.addButton(context, el);
        }
        this.add(context, "search", first(".o_searchview_input"), `${inside}.o_searchview_input`, {
            label: "",
        });
        const facets = [
            ["facet", ".o_searchview_facet:not(:has(.oi-group))"],
            ["grouped", ".o_searchview_facet:has(.oi-group)"],
        ];
        for (const [kind, selector] of facets) {
            const found = visible(root, selector);
            this.add(context, kind, found[0], inside + selector, {
                label: found.map((el) => clean(el.innerText)).join(", "),
                // The one that the AI gets
                brief: found.map(facetName).join(", "),
            });
        }
        const toggler = first(".o_searchview_dropdown_toggler");
        this.add(context, "filters", toggler, `${inside}.o_searchview_dropdown_toggler`);
        const views = visible(root, ".o_cp_switch_buttons .o_switch_view");
        if (views.length > 1) {
            this.add(context, "views", views[0], `${inside}.o_cp_switch_buttons`, {
                label: views.map(nameOf).join(", "),
            });
        }
    }

    addButton(context, el, kind = "button") {
        const name = el.getAttribute("name");
        const label = nameOf(el);
        if (!name || !label || context.parts.some((part) => part.name === name)) {
            return;
        }
        const selector = `${context.inside}button[name='${CSS.escape(name)}']`;
        const main = el.matches(".btn-primary, .oe_highlight");
        this.add(context, kind, el, selector, { name, main, help: clean(el.dataset.tooltip) });
    }

    readRecords(context) {
        const { root, inside, view } = context;
        const selector = RECORDS[view];
        if (selector) {
            const [record] = visible(root, selector);
            this.add(context, "record", record, inside + selector, { label: "" });
        }
        const totals = visible(root, "tfoot .o_list_number").filter((el) => clean(el.innerText));
        if (view === "list" && totals.length) {
            this.add(context, "total", totals[0], `${inside}.o_list_table tfoot tr`, { label: "" });
        }
        if (["pivot", "graph"].includes(view)) {
            const toggle = `.o_${view}_buttons .dropdown-toggle, .o_${view}_view .o-dropdown`;
            this.add(context, "measures", visible(root, toggle)[0], toggle);
        }
    }

    readForm(context) {
        const { root, inside } = context;
        const status = visible(root, ".o_statusbar_status .o_arrow_button_current")[0];
        if (status) {
            const { fieldName } = status.closest("[name]")?.dataset || {};
            this.add(context, "status", status, `${inside}.o_statusbar_status`, { fieldName });
        }
        const buttons = [".o_statusbar_buttons", ".o_form_sheet", ".modal-footer"];
        for (const el of visible(root, buttons.map((area) => `${area} button[name]`).join(","))) {
            const related = el.matches(".oe_stat_button");
            this.addButton(context, el, related ? "link" : "button");
        }
        if (this.ui.isSmall) {
            const [folded] = visible(root, BAR_ON_PHONE);
            this.add(context, "folded", folded, BAR_ON_PHONE);
        }
        for (const el of visible(root, ".o_notebook_headers .nav-link[name]")) {
            const name = el.getAttribute("name");
            const selector = `${inside}.o_notebook_headers [name='${CSS.escape(name)}']`;
            this.add(context, "tab", el, selector, { name, active: el.matches(".active") });
        }
        this.readFields(context);
        this.readClosedTabs(context);
        const chatter = root.querySelector(".o-mail-Chatter-topbar");
        if (chatter && isVisible(chatter)) {
            this.add(context, "chatter", chatter, ".o-mail-Chatter-topbar", { label: "" });
        }
    }

    /** One field, with what can be written in it when the view of the form knows it. */
    addField({ inside, fields, own, record, parts }, name, label, { tab, ...state }) {
        const known = own.get(name);
        const info = fields[name] || {};
        const selector = `${inside}.o_field_widget[name='${CSS.escape(name)}']`;
        const part = { kind: "field", type: info.type || "", selector, write: false, tab };
        const canWrite = Boolean(known) && !state.readonly && !known.isPassword;
        const more = canWrite
            ? { domain: known.domain, columns: known.columns, ...writtenIn(record, known) }
            : {};
        parts.push({ ...part, name, label, help: clean(info.help), canWrite, ...state, ...more });
        const other = canWrite && known.other?.name;
        if (other && fields[other] && !own.has(other)) {
            // Two dates in the same place: each one has its own name.
            const { type, string, help } = fields[other];
            const date = { name: other, label: clean(string), help: clean(help), type, canWrite };
            const written = writtenIn(record, { name: other, columns: [] });
            parts.push({ ...part, ...date, ...written, empty: !record.data[other] });
        }
    }

    readClosedTabs(context) {
        const { own, parts } = context;
        const closed = parts.filter(({ kind, active }) => kind === "tab" && !active);
        const known = new Set(parts.filter(({ kind }) => kind === "field").map((p) => p.name));
        let left = MAX_IN_TABS;
        for (const field of closed.length ? own.values() : []) {
            const { name, required, empty, readonly } = field;
            const isIn = ({ name: page, label: title }) =>
                field.tab && (page === field.tab.name || title === field.tab.label);
            const tab = closed.find(isIn);
            const label = clean(field.label);
            if (!tab || !label || known.has(name) || !left) {
                continue;
            }
            left--;
            this.addField(context, name, label, {
                required,
                empty,
                readonly,
                tab: { label: tab.label, selector: tab.selector },
            });
        }
    }

    readFields(context) {
        const { root, fields, own } = context;
        const seen = new Set();
        for (const el of visible(root, ".o_field_widget[name]")) {
            const name = el.getAttribute("name");
            const isInner = el.parentElement.closest(".o_field_widget, .o_statusbar_status");
            if (seen.has(name) || isInner || el.closest(".o_statusbar_status")) {
                continue;
            }
            seen.add(name);
            const known = own.get(name);
            const label = labelOf(el) || clean(known?.label) || clean(fields[name]?.string);
            if (!label || seen.size > MAX_FIELDS) {
                continue;
            }
            const readonly = el.matches(".o_readonly_modifier") || Boolean(known?.readonly);
            this.addField(context, name, label, {
                required: el.matches(".o_required_modifier") && !readonly,
                empty: !readonly && !hasValue(el),
                readonly,
            });
        }
    }
}
