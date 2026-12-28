import { clamp, overlap, union } from "../core/geometry";

/**
 * What the frog sees and touches on the screen. Everything that reads or clicks
 * the page of Odoo is here, so a change of its markup is fixed in one place.
 */

export const OWN = ".o_pai";
const DIALOG = ".o_dialog:not(.o_inactive_modal) > .modal";
/** The rows that Odoo invents to fill an empty screen: they open nothing. */
const SAMPLE = ".o_view_sample_data :is(.o_data_row, .o_kanban_record, .o_group_header)";
const OPEN_LISTS = [
    ".o-autocomplete--dropdown-menu",
    ".o_datetime_picker",
    ".o_select_menu_menu",
    ".o_searchview_autocomplete",
].join(",");

/**
 * The closed list of what the frog may click by itself: nothing in it writes in
 * the database. A guide cannot add anything to it.
 */
const SAFE = [
    // Apps and menus
    "a[data-menu-xmlid]",
    "button[data-menu-xmlid]",
    ".o_menu_item[data-menu-xmlid]",
    ".o_app[data-menu-xmlid]",
    ".o_app_menu_sidebar li[data-menu-xmlid]",
    ".o_navbar_apps_menu button",
    ".o_menu_toggle",
    ".o_mobile_menu_toggle",
    ".o_menu_sections_more button",
    ".o_sidebar_topbar .btn",
    ".o_user_menu button",
    "[data-menu='settings']",
    ".o_phyllobit_apps_btn",
    ".o_phyllobit_sidebar_home",
    // The clocks of the top bar: the activities and the attendance only open a list
    ".o_menu_systray button:has(> .fa-clock-o)",
    ".o_menu_systray button:has(> .fa-circle)",
    // Tabs, views and search
    ".o_notebook_headers .nav-link",
    ".o_switch_view",
    ".o_searchview_dropdown_toggler",
    ".o_control_panel button:has(> .fa-search)",
    ".o_filter_menu .o_menu_item",
    ".o_group_by_menu .o_menu_item",
    ".o_search_bar_menu .o_accordion_toggle",
    ".o_cp_action_menus .dropdown-toggle",
    ".o_control_panel_collapsed_create.dropdown-toggle",
    ".o_cp_switch_buttons .dropdown-toggle", // the views on a phone…
    ".o-dropdown--menu .o-dropdown-item:has(> .oi-view-list)",
    ".o-form-buttonbox .o_button_more",
    // An empty form or an empty line: nothing is saved until the user saves it
    ".o_list_button_add",
    ".o-kanban-button-new",
    ".o-calendar-button-new",
    ".btn-time-off",
    ".o_form_button_create",
    ".o_field_x2many_list_row_add a",
    ".o_x2m_control_panel .o_cp_buttons button:not([name])", // the same line on a phone
    // What only shows or hides a part of the screen
    ".o_form_view .btn-show-ovn", // the chatter, folded by «Show/Hide Chatter»
    // The assistant itself
    ".o_pai_frog",
    ".o_pai_input",
].join(",");

// Always for the user, even if it looks like something of the list above.
const NEVER = [
    ".o_form_button_save",
    ".o_list_button_save",
    ".o_form_button_remove",
    ".modal-footer .btn",
    "button[type='submit']",
    ".o_save_favorite",
].join(",");

/** Elements that leave the current screen: Odoo saves a form in edition then. */
const LEAVES = "[data-menu-xmlid], .o_switch_view, .o_form_button_create";

export function boxOf(el) {
    const { x, y, width, height } = el.getBoundingClientRect();
    return { x, y, width, height };
}

export function isVisible(el) {
    if (!el?.isConnected) {
        return false;
    }
    const { width, height } = el.getBoundingClientRect();
    if (width < 2 || height < 2) {
        return false;
    }
    if (el.checkVisibility) {
        return el.checkVisibility({ checkVisibilityCSS: true });
    }
    return getComputedStyle(el).visibility !== "hidden";
}

/** In sight, and not one of the invented rows of an empty screen. */
function isReal(el) {
    return isVisible(el) && !el.closest(SAMPLE);
}

function isInWindow(box) {
    const x = box.x + box.width / 2;
    const y = box.y + box.height / 2;
    return x >= 0 && y >= 0 && x <= window.innerWidth && y <= window.innerHeight;
}

/** The dialog in front, if there is one. */
export function frontDialog() {
    const dialogs = [...document.querySelectorAll(DIALOG)].filter(isVisible);
    return dialogs.at(-1) || null;
}

/** The menu of the user of a phone, which covers the whole screen. */
export function closeUserMenu() {
    document.querySelector(".o_burger_menu .o_sidebar_close")?.click();
}

/** The button that finishes a dialog. */
export function mainButton(dialog) {
    const buttons = dialog.querySelectorAll(".modal-footer .btn-primary");
    return [...buttons].find((el) => isVisible(el) && !el.disabled) || null;
}

/** What is in front at the middle of a box, or null if there is nothing over it. */
function coverOf(el, box) {
    const x = clamp(box.x + box.width / 2, 0, window.innerWidth - 1);
    const y = clamp(box.y + box.height / 2, 0, window.innerHeight - 1);
    const top = document.elementsFromPoint(x, y).find((other) => !other.closest(OWN));
    return !top || el.contains(top) || top.contains(el) ? null : top;
}

/** The part of the screen that scrolls and has the element out of its visible piece. */
function scrolledOutOf(el) {
    const { x, y, width, height } = boxOf(el);
    // Of a long list, its beginning is enough.
    const middle = { x: x + width / 2, y: y + Math.min(height, 200) / 2, width: 1, height: 1 };
    for (let area = el.parentElement; area; area = area.parentElement) {
        const { overflowY } = getComputedStyle(area);
        if (["auto", "scroll"].includes(overflowY) && !overlap(boxOf(area), middle)) {
            return area;
        }
    }
    return null;
}

/** False when something else covers the element (a dialog, the home menu). */
export function isReachable(el) {
    const dialog = frontDialog();
    if (dialog?.contains(el)) {
        return true;
    }
    const box = boxOf(el);
    if (!isInWindow(box)) {
        return !dialog;
    }
    const cover = coverOf(el, box);
    if (!cover) {
        return true;
    }
    // Two pieces of the same field (an input under its icon) or of the same row.
    const shared = el.closest(".o_field_widget, .o_cell, .o_data_row, .btn-group");
    if (shared?.contains(cover)) {
        return true;
    }
    // Further up or down in its part of the screen: it is enough to scroll.
    const area = scrolledOutOf(el);
    return Boolean(area) && !coverOf(area, boxOf(area));
}

function queryAll(selector) {
    try {
        return document.querySelectorAll(selector);
    } catch {
        // A wrong selector never breaks the screen: the step is just not found.
        console.warn(`Phyllobit AI Assistant: wrong selector ${selector}`);
        return [];
    }
}

/**
 * The first element in sight for a list of selectors, the best one first.
 *
 * @param {string[]} selectors
 * @returns {HTMLElement|null}
 */
export function find(selectors) {
    for (const selector of selectors || []) {
        for (const el of queryAll(selector)) {
            if (isReal(el) && isReachable(el)) {
                return el;
            }
        }
    }
    return null;
}

/** The menu «More» of the box of buttons of a form. */
const MORE_BUTTONS = ".o-form-buttonbox .o_button_more:not(.show)";
/** On a phone, the one that has all the buttons of the bar of a form. */
const BAR_BUTTONS = ".o_form_view .o_cp_action_menus button:has(> .fa-cog):not(.show)";

/**
 * The closed menus that have the button of a step, or that can have it, in the order
 * they have to be opened.
 */
export function foldedMenus(selectors = [], isSmall = false) {
    // The ones beside «New» are there, hidden in their list…
    const lists = selectors
        .flatMap((selector) => [...queryAll(selector)])
        .map((el) => el.closest(".dropdown-menu:not(.show)")?.parentElement)
        .map((place) => place?.querySelector(":scope > .dropdown-toggle"));
    // …but the ones of a form are not drawn until their menu opens.
    const isOfForm = selectors.some((selector) => /^(\.\S+ )?button\[name/.test(selector));
    const menus = isSmall ? `${BAR_BUTTONS}, ${MORE_BUTTONS}` : MORE_BUTTONS;
    return [...lists, ...(isOfForm ? queryAll(menus) : [])].filter((el) => el && isReal(el));
}

/** An element is there, even if something covers it. */
export function exists(selectors) {
    return (selectors || []).some((selector) => [...queryAll(selector)].some(isReal));
}

/** The box of the options of a field, which can be much narrower than it. */
function optionsBox(el) {
    const pieces = el.matches(".o_radio_item")
        ? el.children
        : el.querySelectorAll(".o_radio_item > *");
    const boxes = [...pieces].filter(isVisible).map(boxOf);
    return boxes.length ? union(boxes) : null;
}

/** What the light surrounds: the whole field with its label, not only its input. */
export function highlightBox(el) {
    if (el.matches(".o_radio_item")) {
        return optionsBox(el) || boxOf(el);
    }
    const field = el.closest(".o_field_widget");
    if (!field || field.closest(".o_list_renderer, .o_kanban_record")) {
        return boxOf(field && !el.matches(".o_data_cell") ? field : el);
    }
    const boxes = [optionsBox(field) || boxOf(field)];
    const id = field.querySelector("[id]")?.id;
    const label = id && document.querySelector(`label[for="${CSS.escape(id)}"]`);
    if (label && isVisible(label)) {
        const box = boxOf(label);
        const near = Math.abs(box.y - boxes[0].y) < 60 && Math.abs(box.x - boxes[0].x) < 420;
        if (near) {
            boxes.push(box);
        }
    }
    return union(boxes);
}

export function radiusOf(el) {
    const field = el.closest(".o_field_widget");
    const radius = parseFloat(getComputedStyle(field || el).borderTopLeftRadius) || 0;
    return Math.min(radius + 6, 18);
}

/** Boxes that must stay in sight: the open list of a field or of a menu. */
export function openLists() {
    const lists = [...document.querySelectorAll(`${OPEN_LISTS}, .o-dropdown--menu`)];
    return lists.filter((el) => isVisible(el) && !el.closest(OWN)).map(boxOf);
}

/** The user is choosing in the list of a field: the guide waits. */
export function isChoosing() {
    return [...document.querySelectorAll(OPEN_LISTS)].some(isVisible);
}

const EMPTY_NUMBER = /^[\s0.,€$£%-]*$/;

const LINES = ".o_data_row:not(.o_selected_row), .o_kanban_record:not(.o_kanban_ghost)";

function isListOfLines(field) {
    return field.matches(".o_field_one2many, .o_field_many2many");
}

/** Fields that are finished when something is chosen, without leaving them. */
export function isChoice(el) {
    const field = el.closest(".o_field_widget") || el;
    const kinds =
        ".o_field_one2many, .o_field_many2many, .o_field_date, .o_field_datetime, .o_field_daterange";
    return (
        field.matches(kinds) ||
        Boolean(
            field.querySelector(
                ".o-autocomplete, select, input[type='radio'], input[type='checkbox'], .o_tag"
            )
        )
    );
}

/** The value of a field as a text, only to know if it has changed. */
export function valueText(el) {
    const field = el.closest(".o_field_widget") || el;
    if (isListOfLines(field)) {
        return String(field.querySelectorAll(LINES).length);
    }
    const parts = [...field.querySelectorAll("input, select, textarea")].map((input) =>
        ["radio", "checkbox"].includes(input.type) ? String(input.checked) : input.value
    );
    if (el.matches("input, select, textarea") && !field.contains(el)) {
        parts.push(el.value);
    }
    parts.push(...[...field.querySelectorAll(".o_tag")].map((tag) => tag.textContent));
    return parts.length ? parts.join("|") : field.textContent.trim();
}

/** Whether the field of an element has something written or chosen. */
export function hasValue(el) {
    const field = el.closest(".o_field_widget") || el;
    if (isListOfLines(field)) {
        return Boolean(field.querySelector(LINES));
    }
    if (field.querySelector(".o_tag")) {
        return true;
    }
    const radios = field.querySelectorAll("input[type='radio']");
    if (radios.length) {
        return [...radios].some((radio) => radio.checked);
    }
    if (field.querySelector("label.o_select_file_button")) {
        // A field for a file, still without it
        return false;
    }
    const select = field.matches("select") ? field : field.querySelector("select");
    if (select) {
        return Boolean(select.value) && select.value !== "false";
    }
    const box = field.querySelector("input[type='checkbox']");
    if (box) {
        return box.checked;
    }
    const input = el.matches("input, textarea")
        ? el
        : field.querySelector("input:not([type='file']), textarea");
    if (input) {
        return !EMPTY_NUMBER.test(input.value);
    }
    const editor = field.querySelector("[contenteditable='true']");
    return Boolean((editor || field).textContent.trim());
}

export function focusIsIn(el) {
    const field = el.closest(".o_field_widget") || el;
    return field.contains(document.activeElement);
}

/** A box where something is written, not one to tick nor a button. */
export function isTextBox(el) {
    const others = ["checkbox", "radio", "button", "submit", "file"];
    return el.matches("textarea") || (el.matches("input") && !others.includes(el.type));
}

/** Pressing it opens the window of the computer where a file is chosen. */
export function asksForFile(el) {
    const place = el.closest(".o_file_input_trigger, label") || el;
    const input = "input[type='file']";
    return Boolean(
        place.matches(input) ||
            place.querySelector(input) ||
            place.parentElement?.querySelector(`:scope > ${input}`)
    );
}

/** A form or a line that is being edited: leaving it would make Odoo save it. */
export function hasUnsavedChanges() {
    const selectors = [
        ".o_form_status_indicator_buttons:not(.invisible) .o_form_button_save",
        ".o_list_button_save",
    ];
    return selectors.some((selector) =>
        [...queryAll(selector)].some((el) => isVisible(el) && !isUntouched(el))
    );
}

/** A new record where nothing has been written yet: Odoo leaves it without saving it. */
function isUntouched(button) {
    if (!button.closest(".o_form_status_indicator_new_record")) {
        return false;
    }
    const form = button.closest(".o_form_view")?.querySelector(".o_form_renderer");
    // What is being typed gets to Odoo when the field is left.
    const typing = form?.querySelector("input:focus, textarea:focus, [contenteditable]:focus");
    return Boolean(form) && !form.matches(".o_form_dirty") && !(typing && hasValue(typing));
}

/** The element goes to another screen. */
export function goesAway(el) {
    return Boolean(el.closest(LEAVES));
}

/** Whether the frog may click the element by itself. */
export function isSafe(el) {
    if (!el?.closest || el.closest(NEVER)) {
        return false;
    }
    if (!el.closest(SAFE)) {
        return false;
    }
    return !(goesAway(el) && hasUnsavedChanges());
}

/** A click as the one of the mouse: what is open closes when it begins. */
export function press(el) {
    const options = { bubbles: true, cancelable: true };
    el.dispatchEvent(new PointerEvent("pointerdown", options));
    el.dispatchEvent(new MouseEvent("mousedown", options));
    el.dispatchEvent(new PointerEvent("pointerup", options));
    el.dispatchEvent(new MouseEvent("mouseup", options));
    el.click();
}

/** Clicks a safe element. Returns false, without touching it, when it is not safe. */
export function clickSafely(el) {
    if (!isSafe(el)) {
        return false;
    }
    press(el);
    return true;
}

/** Brings the element to the middle of the screen when it is out of it. */
export function bringIntoView(el, smooth) {
    const box = boxOf(el);
    const navbar = document.querySelector(".o_main_navbar");
    const top = navbar ? navbar.getBoundingClientRect().bottom : 0;
    const fits = box.y >= top && box.y + Math.min(box.height, 200) <= window.innerHeight - 8;
    if (fits && !scrolledOutOf(el)) {
        return false;
    }
    el.scrollIntoView({
        block: box.height > window.innerHeight * 0.6 ? "start" : "center",
        inline: "nearest",
        behavior: smooth ? "smooth" : "auto",
    });
    return true;
}

export function prefersReducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

const isExpanded = (el) => el.getAttribute("aria-expanded") === "true" || el.matches(".show");

/** The first element in sight of a menu, leaving out the titles of a group. */
function menuEntry(menu) {
    const id = CSS.escape(menu.xmlid);
    return find([
        `a[data-menu-xmlid="${id}"]`,
        `.o_menu_item[data-menu-xmlid="${id}"]`,
        `.o_app[data-menu-xmlid="${id}"]`,
        `li[data-menu-xmlid="${id}"]`,
    ]);
}

/**
 * The next element to click on the way to a menu.
 *
 * @param {Object[]} chain menus from the app to the entry (see menuChain)
 * @param {boolean} inApp the app of that menu is the one on the screen
 * @returns {{el: HTMLElement, kind: string, menu: Object}|null}
 */
export function nextOnTheWay(chain, inApp) {
    const entry = chain.at(-1);
    const app = chain[0];
    let el = menuEntry(entry);
    if (el) {
        return { el, kind: chain.length === 1 ? "app" : "entry", menu: entry };
    }
    for (const menu of chain.slice(1, -1).reverse()) {
        el = find([`button[data-menu-xmlid="${CSS.escape(menu.xmlid)}"]`]);
        if (el && !isExpanded(el)) {
            return { el, kind: "section", menu };
        }
    }
    if (chain.length > 1 && inApp) {
        el = find([".o_menu_sections_more button"]);
        if (el && !isExpanded(el)) {
            return { el, kind: "more", menu: entry };
        }
        // On a phone the menus of the app are in a panel.
        el = find([".o_menu_toggle", ".o_phyllobit_panel_toggle"]);
        if (el) {
            return { el, kind: "section", menu: app };
        }
    } else if (chain.length > 1) {
        el = menuEntry(app);
        if (el) {
            return { el, kind: "app", menu: app };
        }
    }
    el = find([
        // In that panel, the button that changes to the list of apps.
        ".o_sidebar_topbar .btn-primary",
        ".o_phyllobit_apps_btn:not(.active)",
        ".o_phyllobit_sidebar_home:not(.active)",
        ".o_navbar_apps_menu button:not([aria-expanded='true'])",
        ".o_menu_toggle",
        ".o_mobile_menu_toggle",
    ]);
    return el ? { el, kind: "apps", menu: app } : null;
}

/** The menus from the app to the one of an XML ID, or null if the user has not it. */
export function menuChain(menuService, xmlid) {
    const menus = menuService.getAll().filter((menu) => menu.id !== "root");
    const parents = new Map();
    for (const menu of menus) {
        for (const child of menu.children) {
            parents.set(child, menu);
        }
    }
    let menu = menus.find((candidate) => candidate.xmlid === xmlid);
    if (!menu) {
        return null;
    }
    // A menu without action of its own opens a list: its first entry is the place.
    while (!menu.actionID && menu.children.length) {
        menu = menuService.getMenu(menu.children[0]);
    }
    const chain = [menu];
    while (parents.has(chain[0].id)) {
        chain.unshift(parents.get(chain[0].id));
    }
    return chain;
}
