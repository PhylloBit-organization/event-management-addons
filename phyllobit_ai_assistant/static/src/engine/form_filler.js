import { markup, toRaw } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { makeContext } from "@web/core/context";
import { deserializeDate, serializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { x2ManyCommands } from "@web/core/orm_service";
import { patch } from "@web/core/utils/patch";
import { extractFieldsFromArchInfo } from "@web/model/relational_model/utils";
import { Field } from "@web/views/fields/field";
import { KanbanRecord } from "@web/views/kanban/kanban_record";
import { ListRenderer } from "@web/views/list/list_renderer";
import { hasAll, inTurns, isRecord, isSame, keyOf, tellLine } from "../core/filling";
import { prefersReducedMotion } from "./dom";
import { fieldsOf, isOpen } from "./open_form";

/**
 * Writes in the open form what the AI has prepared, as if the user typed it: with the
 * same rules of Odoo and as the same user. It saves nothing: that is only for the user,
 * and until they do it, what has been written is marked.
 */

const { DateTime } = luxon;

// Between two fields, so that the user sees it being written.
const PACE = 90;
// A date with its time, as the user reads it: the same clock as the page.
const CLOCK = "yyyy-MM-dd HH:mm:ss";

// ------------------------------------------------------------------------- marks

// Of each record, what was written in its fields: {name: {key, label, told}}
const marks = new WeakMap();
// Of each line, the field that says what it is: the first one that was given
const names = new WeakMap();

/** The value of a field as plain data. */
function plainValue(record, name) {
    const value = record.data[name];
    const { type } = record.fields[name];
    if (type === "many2many") {
        return value?.currentIds || [];
    }
    if (!value || !["date", "datetime"].includes(type)) {
        return value;
    }
    const isDay = type === "date";
    return isDay ? serializeDate(value) : value.toFormat(CLOCK, { numberingSystem: "latn" });
}

const keyNow = (record, name) => keyOf(record.fields[name].type, plainValue(record, name));

/** What was written, while it is still there. What the user changes is theirs. */
function markOf(record, name) {
    const mark = marks.get(toRaw(record))?.get(name);
    return mark && record.dirty && mark.key === keyNow(record, name) ? mark : null;
}

function marksIn(record) {
    const fields = [...(marks.get(toRaw(record))?.keys() || [])];
    return fields.map((name) => markOf(record, name)).filter(Boolean);
}

/** How a line is told: what it is, and what has been written in it now. */
function lineTold(line, cells) {
    const raw = toRaw(line);
    const written = cells.map((cell) => ({ ...cell, told: toldOf(line, cell) }));
    names.set(raw, names.get(raw) || written[0].name);
    const name = names.get(raw);
    const { told: title } = markOf(line, name) || written[0];
    const others = written.filter((cell) => cell.name !== name);
    return { title, cells: others.map(({ label, told }) => ({ label, told })) };
}

/** The lines of a list that the assistant has written. */
function linesOf(record, name) {
    return (record.data[name]?.records || []).filter((line) => marksIn(line).length);
}

/**
 * What the assistant has written in a field and is still there: it is all that the AI
 * gets of the content of a form.
 *
 * @param {Object} field one of «fieldsOf»
 * @returns {{value: string, rows: string[], lines: Object[]}} rows: what each one of its
 *   lines says; lines: their records, to change them later
 */
export function writtenIn(record, { name, columns }) {
    if (!columns.length) {
        return { value: markOf(record, name)?.told || "", rows: [], lines: [] };
    }
    const lines = linesOf(record, name);
    return { value: "", rows: lines.map((line) => tellLine(marksIn(line))), lines };
}

patch(Field.prototype, {
    get classNames() {
        const { name, record } = this.props;
        const own = super.classNames;
        // Odoo draws a field again when something that it has read changes: its value is
        // read here also without a mark.
        const isWritten = record.data[name] !== undefined && markOf(record, name);
        return isWritten ? { ...own, o_pai_written: true } : own;
    },
});

patch(ListRenderer.prototype, {
    getRowClass(record) {
        const own = super.getRowClass(...arguments);
        return marksIn(record).length ? `${own} o_pai_written_row` : own;
    },
});

// On a phone the lines are cards.
patch(KanbanRecord.prototype, {
    getRecordClasses() {
        const own = super.getRecordClasses(...arguments);
        return marksIn(this.props.record).length ? `${own} o_pai_written_row` : own;
    },
});

// ------------------------------------------------------------------------ values

/** A value of the server as the form keeps it. */
function asInForm(type, value, isAdded, now) {
    if (type === "many2one" && !isRecord(value)) {
        // Without its number, Odoo would create it.
        throw new Error(_t("it couldn't be found"));
    }
    switch (type) {
        case "date":
            return deserializeDate(value);
        case "datetime":
            return DateTime.fromFormat(value, CLOCK, { numberingSystem: "latn" });
        case "html":
            return markup(value);
        case "many2many": {
            const ids = value.filter(isRecord).map(([id]) => id);
            return isAdded
                ? ids.filter((id) => !now.includes(id)).map((id) => x2ManyCommands.link(id))
                : [x2ManyCommands.set(ids)];
        }
    }
    return value;
}

/** It is written as it was asked for: Odoo has not put another value. */
function isKept(record, { name, value }) {
    const { type } = record.fields[name];
    const now = plainValue(record, name);
    return type === "many2many" ? hasAll(now, value) : isSame(type, now, value);
}

/** What is told of it: a text, as Odoo has left it. */
function toldOf(record, { name, told }) {
    return record.fields[name].type === "char" ? String(record.data[name] || told) : told;
}

/**
 * @param {Object[]} items {name, label, value, told}
 * @param {boolean} [isAdded] the records of a list are added to the ones that it has
 */
async function write(record, items, isAdded = false) {
    const changes = {};
    for (const { name, value } of items) {
        const { type } = record.fields[name];
        changes[name] = asInForm(type, value, isAdded, plainValue(record, name));
    }
    const raw = toRaw(record);
    marks.set(raw, marks.get(raw) || new Map());
    const own = marks.get(raw);
    const before = new Map(own);
    for (const { name, label, value, told } of items) {
        own.set(name, { key: keyOf(record.fields[name].type, value), label, told });
    }
    try {
        await record.update(changes);
    } catch (error) {
        marks.set(raw, before);
        throw error;
    }
    for (const item of items) {
        if (isKept(record, item)) {
            const mark = { key: keyNow(record, item.name), told: toldOf(record, item) };
            Object.assign(own.get(item.name), mark);
        } else {
            own.delete(item.name);
        }
    }
}

const pause = (time) => new Promise((resolve) => browser.setTimeout(resolve, time));

/** A line is one of a list, also when it comes from another drawing of the page. */
const isIn = (list, line) => list.records.some((one) => toRaw(one) === toRaw(line));

/** What Odoo says of what it does not take. */
const reasonOf = (error) => error.data?.message || error.message || "";

/** One form that is being filled in. */
class Filler {
    constructor(form, { known = {}, onStep = () => {}, isStopped = () => false } = {}) {
        this.form = form;
        this.record = form.model.root;
        this.known = known;
        this.onStep = onStep;
        this.isStopped = isStopped;
        this.report = { fields: [], lines: [], left: [], missing: [], isStopped: false };
    }

    async fill({ fields = [], lines = [] }) {
        this.total = fields.length + lines.reduce((sum, { rows }) => sum + rows.length, 0);
        this.done = 0;
        const written = await this.fillFields(this.inOrder(fields));
        for (const list of lines) {
            await this.fillLines(list);
        }
        for (const item of written) {
            // What goes in a line can change the head of a document: once more.
            const why = isKept(this.record, item) ? "" : await this.tryField(item);
            this.tell(item, why);
        }
        if (isOpen(this.form)) {
            const missing = fieldsOf(this.form).filter(({ required, empty }) => required && empty);
            this.report.missing = missing.map(({ label }) => label).filter(Boolean);
            // Also the marks of what already had that value.
            this.form.render(true);
        }
        return this.report;
    }

    /** The user can stop it or leave the form at any moment. */
    canGoOn() {
        this.report.isStopped ||= this.isStopped() || !isOpen(this.form);
        return !this.report.isStopped;
    }

    step() {
        this.onStep(++this.done, this.total);
    }

    leave({ label, told = "" }, why = "") {
        this.report.left.push({ label, told, why: why || _t("Odoo has put another value") });
    }

    /** One field, at the end: it is there or it is not. */
    tell(item, why) {
        if (isKept(this.record, item)) {
            this.report.fields.push({ label: item.label, told: toldOf(this.record, item) });
        } else {
            this.leave(item, why);
        }
    }

    /** A field as it is now: what was written before can have changed it. */
    fieldOf(name) {
        return fieldsOf(this.form).find((one) => one.name === name || one.other?.name === name);
    }

    /** In the order of the form, as the user would do it. */
    inOrder(items) {
        const all = fieldsOf(this.form);
        const placeOf = ({ name }) =>
            all.findIndex((one) => one.name === name || one.other?.name === name);
        return [...items].sort((a, b) => placeOf(a) - placeOf(b));
    }

    /** @returns {Promise<Object[]>} the ones that have been written */
    async fillFields(items) {
        const tried = new Map();
        for (const item of items) {
            if (!this.canGoOn()) {
                break;
            }
            tried.set(item, await this.tryField(item));
            this.step();
            await pause(prefersReducedMotion() ? 0 : PACE);
        }
        const written = [];
        for (const [item, failure] of tried) {
            // One field can change another that was already written: once more.
            const why = isKept(this.record, item) ? "" : await this.tryField(item);
            if (isKept(this.record, item)) {
                written.push(item);
            } else {
                this.leave(item, why || failure);
            }
        }
        return written;
    }

    /** @returns {Promise<string>} why it could not be written, or "" */
    async tryField(item) {
        const field = this.fieldOf(item.name);
        if (!field || field.readonly) {
            return _t("it can't be changed in this record");
        }
        try {
            await write(this.record, [item], !this.record.isNew);
            return "";
        } catch (error) {
            return reasonOf(error);
        }
    }

    async fillLines({ name, label, rows }) {
        const list = this.record.data[name];
        if (list.editedRecord && !(await list.leaveEditMode())) {
            this.leave({ label }, _t("there is a line half written: finish it first"));
            return;
        }
        const written = [];
        for (const row of rows) {
            if (!this.canGoOn()) {
                break;
            }
            const told = await this.tryLine(name, row);
            if (told) {
                written.push(told);
            }
            this.step();
        }
        if (written.length) {
            this.report.lines.push({ label, rows: written });
        }
    }

    /** @returns {Promise<Object|null>} what is written in it, or null when it could not be */
    async tryLine(name, { line: number, cells }) {
        const list = this.record.data[name];
        const typed = cells.map((cell) => ({ ...cell, type: list.fields[cell.name].type }));
        let line = null;
        try {
            line = await (number ? this.openLine(name, number) : this.addLine(name));
            for (const turn of inTurns(typed)) {
                await write(line, turn);
            }
            const lost = typed.filter((cell) => !isKept(line, cell));
            if (lost.length) {
                await write(line, lost);
            }
            await this.closeLine(name, line);
        } catch (error) {
            this.leave({ label: tellLine(cells) }, reasonOf(error));
            if (line && !number && isIn(list, line)) {
                // Half a line is worse than none.
                await list.delete(line);
            }
            return null;
        }
        for (const cell of typed.filter((one) => !isKept(line, one))) {
            this.leave(cell);
        }
        const written = typed.filter((cell) => isKept(line, cell));
        return written.length ? lineTold(line, written) : null;
    }

    /** One of the lines that the AI has read, by its number. */
    async openLine(name, number) {
        const line = this.known[name]?.[number - 1];
        const list = this.record.data[name];
        if (!line || !isIn(list, line)) {
            throw new Error(_t("that line is no longer there"));
        }
        const small = this.smallForm(name);
        return small ? list.extendRecord({ ...small, mode: "readonly" }, line) : line;
    }

    /** A new line at the end, as with «Add a line» but without staying in it. */
    addLine(name) {
        const { creates = [] } = this.fieldOf(name).info.views.list || {};
        const lines = creates.filter(({ type }) => type === "create");
        // A section or a note have it as well.
        const own = lines.find(({ context }) => !/display_type/.test(context || "")) || lines[0];
        const list = this.record.data[name];
        const small = this.smallForm(name);
        if (small) {
            const context = makeContext([list.context, own?.context || {}]);
            return list.extendRecord({ ...small, context, mode: "readonly" });
        }
        const context = makeContext([own?.context || {}]);
        return list.addNewRecord({ context, mode: "readonly", position: "bottom" });
    }

    /** The fields of the small form of a line, when its lines are written there. */
    smallForm(name) {
        const { info, lineView } = this.fieldOf(name);
        const { form } = info.views;
        return lineView === "form" ? extractFieldsFromArchInfo(form, form.fields) : null;
    }

    /** The small form of a line is accepted: it goes to the list, and it is not open. */
    async closeLine(name, line) {
        if (this.smallForm(name)) {
            const list = this.record.data[name];
            await list.validateExtendedRecord(line);
            await list.editedRecord?.switchMode("readonly");
        }
    }
}

/**
 * @param {FormController} form the one that was read («screen.form»)
 * @param {{fields: Object[], lines: Object[]}} act what the server has checked
 *   (models/ai_form.py)
 * @param {Object} [options]
 * @param {Object} [options.known] {name: lines}, the ones that the AI knows by their
 *   number (see writtenIn)
 * @param {Function} [options.onStep] (done, total) => …
 * @param {Function} [options.isStopped] the user does not want to go on
 * @returns {Promise<Object>} {fields: [{label, told}], lines: [{label, rows: [{title,
 *   cells: [{label, told}]}]}], left: [{label, told, why}], missing: [label], isStopped}:
 *   what is written, what could not be and the required fields that are still empty
 */
export function fillForm(form, act, options) {
    return new Filler(form, options).fill(act);
}
