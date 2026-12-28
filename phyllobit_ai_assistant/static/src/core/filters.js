// The filters of a quick question: the JSON that is kept, and the rows of its form.

// These operators say it all by themselves.
const ALONE = ["filled", "empty"];
// Only with these ones there can be several values.
const SEVERAL = ["is", "is_not"];
const NUMBERS = ["integer", "float", "monetary"];
const DATES = ["date", "datetime"];
const RELATIONS = ["many2one", "many2many", "one2many"];

const isNothing = (value) => value === undefined || value === null || value === "";

/**
 * @param {string} text the JSON of a question
 * @returns {{field: string, operator: string, values: Array}[]}
 */
export function readFilters(text) {
    let filters = [];
    try {
        filters = JSON.parse(text || "[]");
    } catch {
        // Written by hand somewhere else: Odoo explains what is wrong when it is saved.
    }
    return (Array.isArray(filters) ? filters : []).map(({ field, operator, value }) => ({
        field: field || "",
        operator: operator || "is",
        values: [value].flat().filter((item) => !isNothing(item)),
    }));
}

/** The shortest JSON that says the same: a value alone, or none when it is not needed. */
export function writeFilters(rows) {
    const filters = rows.map(({ field, operator, values }) => {
        const [first, ...others] = values;
        const value = others.length ? { value: values } : { value: first };
        return { field, operator, ...(values.length ? value : {}) };
    });
    return JSON.stringify(filters);
}

/**
 * A filter by some field, with the first of its operators.
 *
 * @param {string} name
 * @param {Object} info what the data says of that field: {type, operators: [[key, label]]}
 */
export function newFilter(name, { type, operators }) {
    return { field: name, operator: operators[0][0], values: type === "boolean" ? [true] : [] };
}

/** The same filter with another operator, and the values that it can keep. */
export function withOperator(filter, operator) {
    const values = SEVERAL.includes(operator) ? filter.values : filter.values.slice(0, 1);
    return { ...filter, operator, values: ALONE.includes(operator) ? [] : values };
}

/** «Late: yes» needs no value; «late: no» does. */
export function withAnswer(filter, { type }, isYes) {
    const yes = type === "boolean" ? [true] : [];
    return { ...filter, values: isYes ? yes : [false] };
}

/** How the value of a filter is chosen; "" when it has none. */
export function editorOf({ type }, operator) {
    if (ALONE.includes(operator)) {
        return "";
    }
    if (["boolean", "condition"].includes(type)) {
        return "answer";
    }
    if (type === "selection") {
        return "options";
    }
    if (NUMBERS.includes(type)) {
        return "number";
    }
    if (DATES.includes(type)) {
        return "period";
    }
    return RELATIONS.includes(type) && SEVERAL.includes(operator) ? "records" : "text";
}

/** It has everything that it needs to be saved. */
export function isComplete({ operator, values }, info) {
    if (!info) {
        return false;
    }
    return ["", "answer"].includes(editorOf(info, operator)) || values.length > 0;
}
