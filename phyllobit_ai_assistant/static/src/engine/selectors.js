import { lastingClasses } from "../core/recording";
import { find } from "./dom";

/**
 * How an element of the page is written down, so that it is found again in any database
 * and in any language: by the names and the classes that Odoo gives it, and never by its
 * text or its position.
 */

export const QUICK = ".o_kanban_quick_create";
/** Where the search for the nearest name ends: from here on, it is the whole screen. */
const AREAS = [
    "body",
    ".o_action_manager",
    ".o_action",
    ".o_content",
    ".o_form_view",
    ".o_form_sheet",
    ".modal",
    ".modal-body",
].join(",");
const KEYS = ["data-menu-xmlid", "data-key", "data-name", "data-menu"];
const MAX_LEVELS = 5;

/** The button of an action has its number as a name, which CSS.escape would change. */
const quoted = (value) => `'${value.replace(/['\\]/g, "\\$&")}'`;

/** «[name='partner_id']» */
export const named = (el) => `[name=${quoted(el.getAttribute("name"))}]`;

export const fieldNamed = (field) => `.o_field_widget${named(field)}`;

export const columnNamed = (name) => `th[data-name=${quoted(name)}]`;

/** The field that has an element inside: for the ones of a line, the list of lines. */
export const fieldOver = (el) => el.parentElement?.closest(".o_field_widget[name]");

/** The part of the page where it is: the same name can be in a form and in its window. */
export function placeOf(el) {
    const lines = fieldOver(el);
    const parts = [
        el.closest(".modal") && ".modal",
        el.closest(QUICK) && QUICK,
        lines && fieldNamed(lines),
        el.closest(".o_selected_row") && ".o_selected_row",
    ];
    return parts
        .filter(Boolean)
        .map((part) => `${part} `)
        .join("");
}

/** The names that an element has by itself, the best ones first. */
function ownNames(el) {
    const names = el.getAttribute("name") ? [el.tagName.toLowerCase() + named(el)] : [];
    for (const key of KEYS) {
        if (el.hasAttribute(key)) {
            names.push(`[${key}=${quoted(el.getAttribute(key))}]`);
        }
    }
    const classes = lastingClasses([...el.classList]).map((name) => `.${CSS.escape(name)}`);
    return [...names, ...classes];
}

/**
 * A selector that finds this element before any other one, or an empty text.
 *
 * @param {HTMLElement} el
 * @param {Object} [options]
 * @param {string} [options.inside] what it has to be inside of
 * @param {number} [options.levels] 1 for the element itself, without its parents
 */
export function selectorOf(el, { inside = placeOf(el), levels = MAX_LEVELS } = {}) {
    let node = el;
    for (let level = 0; node && level < levels && !node.matches(AREAS); level++) {
        const parents = node.parentElement ? ownNames(node.parentElement) : [];
        for (const own of ownNames(node)) {
            const candidates = [own, ...parents.map((parent) => `${parent} ${own}`)];
            const found = candidates.find((candidate) => find([inside + candidate]) === node);
            if (found) {
                return inside + found;
            }
        }
        node = node.parentElement;
    }
    return "";
}
