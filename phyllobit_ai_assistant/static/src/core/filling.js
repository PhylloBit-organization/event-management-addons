/**
 * What is decided about a form that the assistant fills in, without Odoo: which columns
 * of a list can be written, whether a value is still the one that was written and what is
 * told afterwards. Pure functions, tested in tests_local.
 */

/**
 * The columns of a list of lines that somebody can write in: the ones in sight first, and
 * then the ones that the user has folded away (the discount, the account…).
 *
 * @param {Object[]} columns {name, label, isHandle, isHidden, isReadonly, isRequired,
 *   isFolded}, in the order of the list
 * @returns {{name: string, label: string, required: boolean}[]}
 */
export function columnsToWrite(columns) {
    const usable = columns.filter((column, index) => {
        const isFirst = columns.findIndex(({ name }) => name === column.name) === index;
        return isFirst && !(column.isHandle || column.isHidden || column.isReadonly);
    });
    const inOrder = [
        ...usable.filter(({ isFolded }) => !isFolded),
        ...usable.filter(({ isFolded }) => isFolded),
    ];
    return inOrder.map(({ name, label, isRequired }) => ({
        name,
        label: label || "",
        required: Boolean(isRequired),
    }));
}

const isList = (value) => Array.isArray(value);

/**
 * A value of a field as a text, to know whether it is still the same one.
 *
 * @param {string} type of the field
 * @param {*} value as plain data: a record is [id, name] or {id}, several are a list of
 *   ids, a date is its text
 */
export function keyOf(type, value) {
    if (value === null || value === undefined || value === false || value === "") {
        return "";
    }
    if (type === "many2one") {
        return String(isList(value) ? value[0] : value.id ?? value);
    }
    if (type === "many2many") {
        const ids = value.map((one) => (isList(one) ? one[0] : one));
        return [...new Set(ids)].sort((a, b) => a - b).join(",");
    }
    if (["integer", "float", "monetary"].includes(type)) {
        // Odoo rounds them to the decimals of the field.
        return String(Math.round(Number(value) * 100) / 100);
    }
    if (type === "html") {
        // The editor writes the same text with other tags.
        return String(value)
            .replace(/<[^>]*>/g, " ")
            .replace(/&nbsp;|\s+/g, " ")
            .trim();
    }
    return String(value).trim();
}

/** The letters and the digits of a text: «+34 954 00 00 00» → «34954000000». */
const essence = (text) =>
    String(text)
        .normalize("NFD")
        .replace(/[^\p{L}\p{N}]/gu, "")
        .toLowerCase();

/**
 * A field has the value that was written in it. Odoo gives some texts its own format (a
 * phone, a tax number), and they are still the same.
 */
export function isSame(type, now, written) {
    if (keyOf(type, now) === keyOf(type, written)) {
        return true;
    }
    const wanted = type === "char" ? essence(written || "") : "";
    return Boolean(wanted) && essence(now || "").includes(wanted);
}

/** [id, name], with an id that exists: without it, Odoo would create the record. */
export function isRecord(value) {
    return isList(value) && Number.isInteger(value[0]) && value[0] > 0;
}

/** Some records are all in a list of ids. */
export function hasAll(ids, records) {
    return records.every(([id]) => ids.includes(id));
}

/** What was written in a line, as it is told: «Product: Cement; Quantity: 3». */
export function tellLine(cells) {
    return cells.map(({ label, told }) => `${label}: ${told}`).join("; ");
}

/**
 * The first thing to write in a line: the records (a product), one by one, because Odoo
 * proposes the rest with them; and the rest afterwards, all of it at once.
 *
 * @param {Object[]} cells {name, type}
 * @returns {Object[][]} the cells of each write
 */
export function inTurns(cells) {
    const records = cells.filter(({ type }) => type === "many2one");
    const rest = cells.filter(({ type }) => type !== "many2one");
    return [...records.map((cell) => [cell]), ...(rest.length ? [rest] : [])];
}
