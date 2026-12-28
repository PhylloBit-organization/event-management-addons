/**
 * A guide made by doing the task: what the administrator presses becomes its steps. Pure
 * functions, tested in tests_local; what is pressed is read in engine/recorder.js.
 *
 * A mark is one thing that has been done: {kind, base, step}. Its kind says how it is
 * joined with the others and what Odoo shows then, its base is the name of the step and
 * its step has the format of the guides.
 */

/** From here on the screen is another one: the same field can be filled in again. */
const TURNS = ["menu", "new", "record", "line", "back"];
/** Once is enough for them in the same screen. */
const ONCE = ["field", "file", "look"];

/** What Odoo can show after a click. */
export const SIGNS = {
    quick: ".o_kanban_quick_create",
    fresh: ".o_form_view .o_form_status_indicator_new_record",
    row: ".o_selected_row",
    dialog: ".modal",
    form: ".o_form_view .o_control_panel",
};
/** What each kind of step waits for, if it is what has appeared. */
const EXPECTED = {
    new: ["quick", "fresh", "row", "dialog"],
    record: ["row", "dialog", "form"],
    press: ["dialog"],
};
const NEW_BY_DEFAULT = [SIGNS.quick, SIGNS.fresh];

const sameTarget = (a, b) => (a.step.target || [])[0] === (b.step.target || [])[0];

/**
 * The marks with a new one. What is repeated is not written twice: a field that is
 * corrected, a button that is pressed again.
 *
 * @param {Object[]} marks
 * @param {Object} mark
 * @returns {Object[]}
 */
export function addMark(marks, mark) {
    const last = marks[marks.length - 1];
    if (mark.kind === "menu" && last?.kind === "menu") {
        // Looking for the place: only the last menu matters.
        return [...marks.slice(0, -1), mark];
    }
    const isTurn = ({ kind }) => TURNS.includes(kind);
    const since = marks.findLastIndex(isTurn);
    const here = ONCE.includes(mark.kind) ? marks.slice(since + 1) : marks.slice(-1);
    const isThere = here.some((other) => other.kind === mark.kind && sameTarget(other, mark));
    return isThere && mark.step.target ? marks : [...marks, mark];
}

/**
 * When a step goes on, by what has appeared after it.
 *
 * @param {Object} mark
 * @param {string[]} shown keys of SIGNS that were not there before
 */
export function settle(mark, shown) {
    const { kind, step } = mark;
    if (step.wait || !EXPECTED[kind]) {
        return mark;
    }
    let signs = EXPECTED[kind].filter((sign) => shown.includes(sign)).map((sign) => SIGNS[sign]);
    if (kind === "new" && !signs.length) {
        signs = NEW_BY_DEFAULT;
    }
    return signs.length ? { ...mark, step: { ...step, wait: "appear", wait_for: signs } } : mark;
}

/** «Order Lines» → «order_lines»: a name for a step. */
export function slug(text) {
    return String(text ?? "")
        .normalize("NFD")
        .replace(/\p{M}/gu, "")
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "_")
        .replace(/^[_\d]+|_+$/g, "")
        .slice(0, 40);
}

/** The steps of the guide, each one with a name of its own. */
export function nameSteps(marks) {
    const used = new Set(["end"]);
    return marks.map(({ base, kind, step }) => {
        const root = slug(base) || kind;
        let id = root;
        for (let number = 2; used.has(id); number++) {
            id = `${root}_${number}`;
        }
        used.add(id);
        return { id, ...step };
    });
}

/**
 * How many steps would be lost: the menu that the recorder writes down by itself when it
 * begins is not one of them.
 * @param {Object} recording {marks, given}
 */
export function stepsDone({ marks, given = 0 }) {
    return Math.max(0, marks.length - given);
}

/**
 * @param {Object} recording {name, marks, model, goodbye}
 * @returns {Object} the guide, as in the files of the modules
 */
export function guideOf({ name, marks, model = "", goodbye = "" }) {
    const [first] = marks;
    return {
        name: name.trim(),
        start: first?.kind === "menu" ? { menu: first.step.menu } : {},
        models: model ? [model] : [],
        steps: [...nameSteps(marks), { id: "end", type: "end", text: goodbye }],
    };
}

// Classes that change while the page is used, or that are in half of its elements.
const PASSING =
    /(^|[_-])(active|animate|disabled|dirty|dragged|empty|edited|focus(ed)?|ghost|hidden|hide|highlight|hover|invalid|invisible|loading|modifier|new|open(ed)?|readonly|required|selected|show|small|sorted|valid|visible)([_-]|$)/;
const COMMON = [
    "o-dropdown",
    "o-dropdown--menu",
    "o-dropdown-item",
    "o_action",
    "o_cell",
    "o_content",
    "o_data_cell",
    "o_field_widget",
    "o_form_label",
    "o_group",
    "o_inner_group",
    "o_input",
    "o_list_number",
    "o_menu_item",
    "o_row",
    "o_td_label",
    "o_view_controller",
    "o_wrap_field",
    "o_wrap_input",
    "o_wrap_label",
];

/** The classes of an element that say what it is, whatever its state is now. */
export function lastingClasses(names) {
    return names.filter(
        (name) => /^(o|oe)[_-]/.test(name) && !PASSING.test(name) && !COMMON.includes(name)
    );
}
