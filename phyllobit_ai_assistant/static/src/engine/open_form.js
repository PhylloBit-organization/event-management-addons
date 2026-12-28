import { onMounted, onWillUnmount } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { evaluateBooleanExpr, evaluateExpr } from "@web/core/py_js/py";
import { patch } from "@web/core/utils/patch";
import { getFieldDomain } from "@web/model/relational_model/utils";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { FormController } from "@web/views/form/form_controller";
import { columnsToWrite } from "../core/filling";

/**
 * What the page does not say and its view does know: the fields of the tabs that are
 * closed, the records that a field takes, the columns of its lines and what the open list
 * is filtered by.
 */

const forms = new Set();
const panels = new Set();
// More than this is not a filter: it is a list of records.
const MAX_DOMAIN = 3000;

function keepIn(all, component) {
    onMounted(() => all.add(component));
    onWillUnmount(() => all.delete(component));
}

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);
        keepIn(forms, this);
    },
});

patch(ControlPanel.prototype, {
    setup() {
        super.setup(...arguments);
        keepIn(panels, this);
    },
});

/** The form that is open in a part of the page, once it has its record. */
export function formIn(root) {
    const form = [...forms].find(({ rootRef }) => rootRef.el && root.contains(rootRef.el));
    return form?.model.root?.evalContextWithVirtualIds ? form : null;
}

/** It has not been closed since it was read. */
export const isOpen = (form) => forms.has(form) && Boolean(form.rootRef.el?.isConnected);

/** A domain that can travel, or nothing: it only makes a search shorter. */
function plainDomain(read) {
    try {
        const text = JSON.stringify(read());
        return text.length > MAX_DOMAIN ? [] : JSON.parse(text);
    } catch {
        return [];
    }
}

/** What the list, the cards or the calendar of a part of the page are filtered by. */
export function domainIn(root) {
    const panel = [...panels].find((one) => one.root?.el && root.contains(one.root.el));
    return plainDomain(() => panel?.env.searchModel?.domain || []);
}

// ------------------------------------------------------------------- one field

export function isTrue(expression, context) {
    try {
        return Boolean(expression) && evaluateBooleanExpr(expression, context);
    } catch {
        return false;
    }
}

/** The field, or something around it in its form, is hidden in this record. */
function isHidden(node, context, root) {
    for (let el = node; el && el !== root; el = el.parentElement) {
        if (isTrue(el.getAttribute("invisible"), context)) {
            return true;
        }
    }
    return false;
}

/** The text with format is an object, also without anything written. */
const isEmpty = (value) =>
    [false, undefined, null].includes(value) || value.count === 0 || String(value) === "";

/** The records that a field takes. */
function domainOf(record, info) {
    return plainDomain(() =>
        info.domain
            ? new Domain(evaluateExpr(info.domain, record.evalContext)).toList()
            : getFieldDomain(record, info.name)
    );
}

/** Whether a field takes new lines in this record: the view can say when. */
function takesLines(record, { options = {} }) {
    const { create } = options;
    if (create === undefined || create === null || typeof create === "boolean") {
        return create !== false;
    }
    try {
        return new Domain(create).contains(record.evalContext);
    } catch {
        return false;
    }
}

/**
 * Where a line is written: in its own «list», or in the small «form» that Odoo opens for
 * each one; on a phone it is nearly always so, because the lines are cards there.
 */
function lineViewOf(record, info) {
    const { type, viewMode, views } = info;
    const shown = type === "one2many" && views?.[viewMode];
    if (!shown?.activeActions?.create || !takesLines(record, info)) {
        return "";
    }
    if (viewMode === "list" && shown.editable) {
        return "list";
    }
    return views.form ? "form" : "";
}

function columnsOfList({ columns }, inList, inLine) {
    return columns
        .filter(({ type }) => type === "field")
        .map((column) => ({
            name: column.name,
            label: column.label,
            isHandle: column.widget === "handle",
            isHidden: isTrue(column.column_invisible, inList) || isTrue(column.invisible, inLine),
            isReadonly: isTrue(column.readonly, inLine),
            isRequired: isTrue(column.required, inLine),
            isFolded: column.optional === "hide",
        }));
}

function columnsOfForm({ xmlDoc, fieldNodes }, inLine) {
    return [...xmlDoc.querySelectorAll("field[name]")]
        .filter((node) => node.parentElement.closest("field, form") === xmlDoc)
        .map((node) => [node, fieldNodes[node.getAttribute("field_id")]])
        .filter(([, info]) => info)
        .map(([node, info]) => ({
            name: info.name,
            label: info.string,
            isHidden: isHidden(node, inLine, xmlDoc),
            isReadonly: isTrue(info.readonly, inLine),
            isRequired: isTrue(info.required, inLine),
        }));
}

/** The columns of the lines of a field that somebody can write in. */
function columnsOf(record, { name, views }, lineView) {
    if (!lineView) {
        return [];
    }
    const inList = record.data[name]?.evalContext || {};
    // The sections and the notes are lines as well: here, only the ones of a product.
    const inLine = { ...inList, display_type: false };
    return columnsToWrite(
        lineView === "list"
            ? columnsOfList(views.list, inList, inLine)
            : columnsOfForm(views.form, inLine)
    );
}

/** The other date of a field with two: only one of them has its place in the view. */
function otherDate({ widget, name, options = {} }) {
    const other = widget === "daterange" && (options.end_date_field || options.start_date_field);
    return other && other !== name ? { name: other, isEnd: other === options.end_date_field } : null;
}

/** The tab where a field is, or nothing. One inside a field is of the window of a line. */
function tabOf(node) {
    const page = node.closest("page");
    const name = page?.getAttribute("name") || "";
    return page ? { name, label: page.getAttribute("string") || name } : null;
}

/**
 * @param {FormController} form
 * @returns {Object[]} the fields that the record shows, in the order of the form and also
 *   the ones of the tabs that are closed: {name, label, type, tab: {name, label}|null,
 *   required, readonly, empty, isPassword, domain, columns, lineView, other: {name,
 *   isEnd}|null, info}; lineView: where its lines are written («list», «form» or
 *   nothing); info is what the view has of it
 */
export function fieldsOf(form) {
    const record = form.model.root;
    const { xmlDoc, fieldNodes } = form.archInfo;
    const context = record.evalContextWithVirtualIds;
    const found = new Map();
    for (const node of xmlDoc.querySelectorAll("field[name]")) {
        const info = fieldNodes[node.getAttribute("field_id")];
        // The same field can be there several times, each one for a kind of record.
        const isOther = !info || found.has(info.name) || node.parentElement.closest("field");
        if (isOther || isHidden(node, context)) {
            continue;
        }
        const readonly = !record.isInEdition || isTrue(info.readonly, context);
        const lineView = readonly ? "" : lineViewOf(record, info);
        const isRelation = ["many2one", "many2many"].includes(info.type);
        found.set(info.name, {
            info,
            name: info.name,
            label: info.string || "",
            type: info.type,
            tab: tabOf(node),
            readonly,
            required: !readonly && isTrue(info.required, context),
            empty: !readonly && isEmpty(record.data[info.name]),
            isPassword: Boolean(info.attrs?.password),
            domain: isRelation && !readonly ? domainOf(record, info) : [],
            lineView,
            columns: columnsOf(record, info, lineView),
            other: readonly ? null : otherDate(info),
        });
    }
    return [...found.values()];
}
