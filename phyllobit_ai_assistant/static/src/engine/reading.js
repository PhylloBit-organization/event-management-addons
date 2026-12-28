import { _t } from "@web/core/l10n/translation";
import { withoutFigures } from "../core/screen_text";
import { asksForFile, find } from "./dom";
import { labelOf, nameOf, NEW, VIEWS } from "./screen";
import {
    columnNamed,
    fieldNamed,
    fieldOver,
    named,
    placeOf,
    QUICK,
    selectorOf,
} from "./selectors";

/**
 * What the administrator does while a guide is recorded, as steps: the element, with a
 * selector that will find it again, and some words to begin with. The words have the names
 * that are on the screen, never the value of a field.
 */

const LISTS = [
    ".o_cp_switch_buttons .o_switch_view.o_list:not(.active)",
    ".o-dropdown--menu .o-dropdown-item:has(> .oi-view-list)",
    ".o_cp_switch_buttons .dropdown-toggle:not(.show)",
];
const SAVE = ".o_form_button_save";
const SAVE_LIST = ".o_list_button_save";
const SAVING = `.o_form_status_indicator_buttons:not(.invisible) ${SAVE}`;
const SAVE_AND_NEW = ".o_form_button_save_new";
const ROW = ".o_data_row";
const CARD = ".o_kanban_record:not(.o_kanban_ghost)";
/**
 * The cards of the screens that are not a view of Odoo: a module adds here the selector
 * of its own, and opening one of them is recorded as opening a record.
 */
export const OWN_CARDS = [];
const MENU = ".o-dropdown--menu";
const COG = ".o_cp_action_menus button:has(> .fa-cog)";
const FILTERS = ".o_searchview_dropdown_toggler";
const STAGES = ".o_statusbar_status";
const TABS = ".o_notebook_headers";
const CALENDAR = ".o_calendar_widget";
const DAYS = ".fc-daygrid-day, .fc-timegrid-col, .fc-timegrid-slot";
/** «More options»: from a small window to its whole form. */
const MORE = [".o-calendar-quick-create--edit-btn", ".btn-link"];

/** The bars where the user goes from one screen to another: the menu is what counts. */
const BARS = [
    ".o_main_navbar",
    ".o_phyllobit_sidebar",
    ".o_phyllobit_home",
    ".o_app_menu_sidebar",
    ".o_command_palette",
].join(",");
/** What throws away, closes, informs or leaves the task: there is nothing to teach in it. */
const NOTHING = [
    // A menu that is open: this closes it
    ":not(input)[aria-expanded='true']",
    ".o_notification",
    ".o_form_button_cancel",
    ".o_list_button_discard",
    ".o_kanban_cancel",
    ".o_external_button",
    ".btn-close",
    ".o_sidebar_close",
    // The width of a column
    ".o_resize",
    // The toolbars of a text
    "[class*='o-we-']",
    `.modal-footer .btn-secondary:not([name], ${SAVE_AND_NEW}, ${MORE[0]})`,
].join(",");
/** A click there is only the way to write: the search is a step when it is done. */
const WRITING = ".o_searchview";
const ACTIVE = [
    "button",
    "a",
    "input",
    "select",
    "textarea",
    "label",
    "summary",
    "[role='button']",
    "[role='menuitem']",
    "[role='tab']",
    "[tabindex='0']",
].join(",");
const BOXES = "textarea, input:not([type='checkbox']):not([type='radio']):not([type='button'])";
const INPUTS = "input, select, textarea, [contenteditable='true']";
/** The types of field whose value is chosen in a list. */
const CHOSEN = ["many2one", "many2many", "selection", "reference"];
const DATES = ".o_field_date, .o_field_datetime, .o_field_daterange, .o_datetime_input";

const clean = (text) =>
    String(text ?? "")
        .replace(/\s+/g, " ")
        .trim();

// -------------------------------------------------------------------------- fields

const isListOfLines = (field) =>
    Boolean(field.querySelector(".o_list_renderer, .o_kanban_renderer")) ||
    field.matches(".o_field_one2many, .o_field_many2many");

/** The field of an element: also the one of its label. */
function fieldOf(target) {
    const label = target.closest("label[for]");
    const input = label && document.getElementById(label.htmlFor);
    return (input || target).closest(".o_field_widget[name]");
}

/**
 * The field where the user can write, at some point of the page. A list or a card only
 * shows the values: they are written when its line is open.
 */
export function fieldAt(target) {
    const field = target.closest(STAGES) ? null : fieldOf(target);
    const isReadOnly = !field || field.matches(".o_readonly_modifier") || isListOfLines(field);
    return isReadOnly || field.closest(`${ROW}:not(.o_selected_row), ${CARD}`) ? null : field;
}

/** A button inside of a field, that does something else than writing in it. */
export const isPart = (target) =>
    Boolean(target.closest("button[name], a[name], .o_external_button")) || asksForFile(target);

/** Some of them are only icons: there is nowhere to write. */
export const hasInput = (field) => Boolean(field.querySelector(INPUTS));

/** What the model of the screen says of a field. In a line or in a window it is another one. */
function infoOf(field, fields) {
    const isInside = fieldOver(field) || field.closest(".modal");
    return (!isInside && fields[field.getAttribute("name")]) || {};
}

function nameOfField(field, fields) {
    const column = columnNamed(field.getAttribute("name"));
    const header = field.closest("table")?.querySelector(column);
    return (
        clean(header?.innerText) ||
        labelOf(field) ||
        // The title of a record has no label, but its model has its name.
        clean(infoOf(field, fields).string) ||
        clean(field.querySelector("[placeholder]")?.placeholder)
    );
}

/** The name of what is pressed. A link inside of a field has a value as its text. */
function labelAt(el, fields) {
    const field = el.closest(".o_field_widget[name]");
    return field && !isListOfLines(field)
        ? nameOfField(field, fields)
        : withoutFigures(nameOf(el));
}

/** What is done in a field: tick, date, choose or write. */
function deedOf(field, type) {
    const has = (selector) => field.matches(selector) || Boolean(field.querySelector(selector));
    const isList = CHOSEN.includes(type) || (!type && has(".o-autocomplete, select, .o_select_menu"));
    if (isList || !hasInput(field)) {
        return "choose";
    }
    if (has(DATES)) {
        return "date";
    }
    if (has("input[type='checkbox']")) {
        return "tick";
    }
    return has("input[type='radio']") ? "choose" : "write";
}

function sayField(deed, label) {
    if (deed === "tick") {
        return label ? _t("Tick **%s** if you need it.", label) : _t("Tick it if you need it.");
    }
    if (deed === "date") {
        return label ? _t("Choose the date: **%s**.", label) : _t("Choose the date.");
    }
    if (deed === "choose") {
        return label ? _t("Choose **%s**.", label) : _t("Choose it here.");
    }
    return label ? _t("Fill in **%s**.", label) : _t("Write it here.");
}

/** The step of a field that is being filled in. */
export function readField(field, fields = {}) {
    const selector = fieldNamed(field);
    const target = [placeOf(field) + selector];
    if (field.closest(".o_selected_row") && fieldOver(field)) {
        // On a phone, a line is filled in in a window.
        target.push(`.modal ${selector}`);
    }
    const deed = deedOf(field, infoOf(field, fields).type);
    // With an icon there is no way to know that it has been chosen.
    const isShown = hasInput(field) || clean(field.textContent);
    return {
        kind: "field",
        base: field.getAttribute("name"),
        step: {
            type: "point",
            text: sayField(deed, nameOfField(field, fields)),
            target,
            wait: isShown ? "value" : "next",
            optional: !field.matches(".o_required_modifier"),
        },
    };
}

// ----------------------------------------------------------------- what is pressed

const point = (kind, base, text, target, more = {}) => ({
    kind,
    base,
    step: { type: "point", text, target: [target].flat(), ...more },
});

const press = (label) => (label ? _t("Press **%s**.", label) : _t("Press here."));

function readTab(el) {
    const place = `${placeOf(el)}${TABS} `;
    const text = _t("Open the tab **%s**.", nameOf(el));
    if (!el.getAttribute("name")) {
        // Its view gives it no name: the words say which one of them it is.
        return point("tab", "tab", text, place.trim());
    }
    return point("tab", `tab ${el.getAttribute("name")}`, text, place + named(el), {
        // It may be the one that is open already.
        wait: "appear",
        wait_for: [`${place}.active${named(el)}`],
        auto_allowed: true,
    });
}

function readView(el) {
    const type = Object.keys(VIEWS).find((view) => el.matches(`.o_${view}`));
    if (!type) {
        return undefined;
    }
    const target = [
        `.o_cp_switch_buttons .o_switch_view.o_${type}`,
        `${MENU} .o-dropdown-item:has(> .oi-view-${type})`,
    ];
    return point("view", type, _t("Switch to the **%s** view.", nameOf(el)), target, {
        wait: "appear",
        wait_for: [`.o_action_manager ${VIEWS[type]}`],
        auto_allowed: true,
    });
}

function readNew(el) {
    const own = NEW.find((selector) => el.matches(selector));
    const others = NEW.filter((selector) => selector !== own);
    const more = { open: LISTS, auto_allowed: true };
    return point("new", "new", press(nameOf(el)), [own, ...others], more);
}

function readLine(el) {
    const place = placeOf(el);
    const adding = `${place}.o_field_x2many_list_row_add`;
    const text = press(nameOf(el));
    if (el.matches("a") && find([`${adding} a`]) !== el) {
        // «Add a section», beside «Add a line»: the words say which one.
        return point("line", "line", text, adding);
    }
    const onPhone = `${place}.o_x2m_control_panel .o_cp_buttons button:not([name])`;
    return point("line", "line", text, [`${adding} a`, onPhone], {
        wait: "appear",
        wait_for: [`${place}.o_selected_row`, ".modal .o_form_view"],
        auto_allowed: true,
    });
}

function readSave(el) {
    if (el.closest(".modal")) {
        return readFinish(el);
    }
    const isForm = el.matches(SAVE);
    return point("save", "save", _t("Save it with this button."), isForm ? SAVE : SAVE_LIST, {
        wait: "disappear",
        wait_for: [isForm ? SAVING : SAVE_LIST],
        user_only: true,
    });
}

/** The button that finishes a window. */
function readFinish(el) {
    const label = nameOf(el);
    const text = label ? _t("Finish with **%s**.", label) : _t("Finish here.");
    const own = [SAVE_AND_NEW, SAVE].find((selector) => el.matches(selector));
    const button = own || (el.hasAttribute("name") ? `button${named(el)}` : ".btn-primary");
    const target = `.modal .modal-footer ${button}`;
    // That one leaves the window open, for another line.
    const isLast = own !== SAVE_AND_NEW;
    const answer = isLast ? { wait: "disappear", wait_for: [".modal"] } : { wait: "click" };
    return point("finish", "finish", text, target, { ...answer, user_only: true });
}

function readButton(el, target, fields) {
    const label = labelAt(el, fields);
    const selector = `${placeOf(el)}${el.tagName.toLowerCase()}${named(el)}`;
    const text = el.matches(".oe_stat_button") ? _t("Press **%s** to open it.", label) : press(label);
    return point("press", el.getAttribute("name").replace(/^action_/, ""), text, selector);
}

/** After «Add» the card stays open for another one; «Edit» opens the record. */
function readQuick(el) {
    const isAdd = el.matches(".o_kanban_add");
    const target = `${QUICK} ${isAdd ? ".o_kanban_add" : ".o_kanban_edit"}`;
    const answer = isAdd ? { wait: "click" } : { wait: "disappear", wait_for: [QUICK] };
    return point("quick", isAdd ? "add" : "edit", press(nameOf(el)), target, {
        ...answer,
        user_only: true,
    });
}

/** An option of the menu that is open. Only some of them can be told apart. */
function readOption(el) {
    const menus = [".o_filter_menu", ".o_group_by_menu", ".o_favorite_menu", MENU];
    const menu = menus.find((selector) => el.closest(selector));
    const own = selectorOf(el, { inside: `${menu} `, levels: 1 });
    const text = own
        ? _t("Choose **%s**.", nameOf(el))
        : _t("Choose **%s** from this menu.", nameOf(el));
    return point("option", "choose", text, own || menu, { wait: "click" });
}

/** A line of a list or a card. What is pressed inside of it goes first. */
function readRecord(el, target, fields) {
    const own = el.matches(ROW) ? ROW : CARD;
    const inner = target.closest(ACTIVE);
    if (inner && inner !== el && el.contains(inner)) {
        const selector = selectorOf(inner, { inside: `${placeOf(el)}${own} ` });
        if (selector) {
            return point("press", "press", press(labelAt(inner, fields)), selector);
        }
    }
    const kinds = fieldOver(el) ? [own] : [own, own === ROW ? CARD : ROW];
    const selectors = kinds.map((kind) => placeOf(el) + kind);
    return point("record", "record", _t("Open the one you need."), selectors);
}

function readFile(field, fields) {
    const label = nameOfField(field, fields);
    const text = label ? _t("Upload the file here: **%s**.", label) : _t("Upload the file here.");
    const target = placeOf(field) + fieldNamed(field);
    return point("file", field.getAttribute("name"), text, target, { wait: "next", optional: true });
}

/** The search is a step with **Enter**, or when one of its proposals is chosen. */
export function readSearch() {
    const text = _t("Type what you're looking for here and press **Enter**.");
    return point("search", "search", text, ".o_searchview_input", { wait: "next" });
}

const readStage = () =>
    point("stage", "stage", _t("Press the stage it moves to."), STAGES, {
        wait: "click",
        user_only: true,
    });

const readFilters = () =>
    point("filters", "filters", _t("Open this menu to filter and group."), FILTERS, {
        wait: "appear",
        wait_for: [".o_filter_menu"],
        auto_allowed: true,
    });

const readCog = () =>
    point("cog", "actions", _t("Open this menu: the other actions are here."), COG, {
        wait: "appear",
        wait_for: [MENU],
        auto_allowed: true,
    });

const readFacet = () =>
    point("facet", "filter off", _t("Remove this filter."), ".o_facet_remove");

const readGroup = () =>
    point("group", "group", _t("Open the group you need."), ".o_group_header");

const readBack = () => point("back", "back", _t("Go back from here."), ".o_breadcrumb .o_back_button");

function readTicks(el) {
    if (el.closest("thead")) {
        const all = `${placeOf(el)}thead .o_list_record_selector`;
        return point("select", "select all", _t("Tick here to select them all."), all);
    }
    const target = `${placeOf(el)}${ROW} .o_list_record_selector`;
    return point("select", "select", _t("Tick the ones you need."), target, { wait: "next" });
}

function readColumn(el) {
    const text = _t("Press **%s** to sort by that column.", clean(el.innerText));
    return point("press", "sort", text, placeOf(el) + columnNamed(el.dataset.name));
}

const readEvent = () =>
    point("record", "event", _t("Open the one you need."), `${CALENDAR} .fc-event`, {
        wait: "appear",
        wait_for: [".o_cw_popover", ".modal"],
    });

function readDay(el) {
    const text = el.matches(".fc-daygrid-day")
        ? _t("Press the day you need.")
        : _t("Press the day and the time you need.");
    return point("press", "day", text, CALENDAR);
}

function readMore(el) {
    const own = MORE.find((selector) => el.matches(selector));
    return point("press", "more", press(nameOf(el)), `.modal .modal-footer ${own}`);
}

/** What can be pressed, by its place in the page: the first one that fits. */
const READERS = [
    [`${TABS} .nav-link`, readTab],
    [".o_switch_view", readView],
    [`${QUICK} .o_kanban_add, ${QUICK} .o_kanban_edit`, readQuick],
    [`${SAVE}, ${SAVE_LIST}`, readSave],
    [
        ".o_field_x2many_list_row_add a, .o_x2m_control_panel .o_cp_buttons button:not([name])",
        readLine,
    ],
    [NEW.join(","), readNew],
    [STAGES, readStage],
    [MORE.map((selector) => `.modal-footer ${selector}`).join(","), readMore],
    [".modal-footer .btn", readFinish],
    ["button[name], a[name]", readButton],
    [FILTERS, readFilters],
    [COG, readCog],
    [".o_facet_remove", readFacet],
    [`.o_filter_menu .o_menu_item, ${MENU} .o-dropdown-item`, readOption],
    [".o_searchview_autocomplete", readSearch],
    [".o_breadcrumb .breadcrumb-item, .o_back_button", readBack],
    [".o_list_record_selector", readTicks],
    ["th[data-name].o_column_sortable", readColumn],
    [`${ROW}, ${CARD}`, readRecord],
    [".o_group_header", readGroup],
    [`${CALENDAR} .fc-event`, readEvent],
    [DAYS, readDay],
];

/**
 * What has been pressed, as a step.
 *
 * @param {HTMLElement} target
 * @param {Object} [fields] the fields of the model of the screen, with their names
 * @returns {Object|null|undefined} null when there is nothing to write down, and undefined
 *   when it would not be found again
 */
export function readPress(target, fields = {}) {
    const isInBar = target.closest(BARS) && !target.closest(".o_menu_systray");
    if (isInBar || target.closest(NOTHING)) {
        return null;
    }
    const field = target.closest(".o_field_widget[name]");
    if (field && asksForFile(target)) {
        return readFile(field, fields);
    }
    for (const [selector, read] of READERS) {
        const el = target.closest(selector);
        if (el) {
            return read(el, target, fields);
        }
    }
    if (target.closest(WRITING)) {
        return null;
    }
    const card = OWN_CARDS.find((selector) => target.closest(selector));
    if (card && !target.closest("button")) {
        return point("record", "record", _t("Open the one you need."), card);
    }
    const el = target.closest(ACTIVE);
    if (!el && getComputedStyle(target).cursor !== "pointer") {
        return null;
    }
    const selector = selectorOf(el || target);
    if (!selector) {
        return undefined;
    }
    if (el?.matches(BOXES)) {
        return point("field", "write", _t("Write it here."), selector, { wait: "value" });
    }
    // What is not a button can have a value as its text: a cell, the name of a group.
    return point("press", "press", press(el ? labelAt(el, fields) : ""), selector);
}

// -------------------------------------------------------------- what is pointed at

/** In a list or in a kanban, what is shown is the first record. */
function readPartOfRecord(row, target) {
    const own = placeOf(row) + (row.matches(ROW) ? ROW : CARD);
    const cell = target.closest("[name]");
    if (!cell || cell === row || !row.contains(cell)) {
        return { target: [own], label: "" };
    }
    const column = row.closest("table")?.querySelector(columnNamed(cell.getAttribute("name")));
    return { target: [`${own} ${named(cell)}`], label: clean(column?.innerText) };
}

/** What the frog can point at, around a point of the page: {target, label}. */
export function readPart(target, fields = {}) {
    const row = target.closest(`${ROW}:not(.o_selected_row), ${CARD}`);
    if (row) {
        return readPartOfRecord(row, target);
    }
    const header = target.closest("th[data-name]");
    if (header) {
        const selector = placeOf(header) + columnNamed(header.dataset.name);
        return { target: [selector], label: clean(header.innerText) };
    }
    const field = target.closest(STAGES) ? null : fieldOf(target);
    const isWhole = field && !isListOfLines(field) && !isPart(target);
    const mark = isWhole || target.closest(BARS) ? null : readPress(target, fields);
    if (mark) {
        const label = labelAt(target.closest(ACTIVE) || target, fields);
        return { target: mark.step.target, label };
    }
    if (field) {
        const selector = placeOf(field) + fieldNamed(field);
        return { target: [selector], label: nameOfField(field, fields) };
    }
    const selector = selectorOf(target);
    return selector ? { target: [selector], label: "" } : null;
}
