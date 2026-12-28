import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { asksForFile, press } from "../src/engine/dom";

/**
 * Test mode of the engine: it does what the frog asks for, as a user would do it, so
 * that a change of a view that breaks a guide is found by its test (tests/test_guides.py).
 */

const POLL = 80;
const TIMEOUT = 45000;
// What writes in the database. It is only pressed when the test asks for it.
const WRITES = [
    "button[name]:not([name='action_schedule_activities'])",
    ".o_form_button_save",
    ".o_list_button_save",
    ".o_save_favorite",
    ".o_kanban_add",
    ".o_kanban_edit",
    ".modal-footer .btn-primary",
    ".o-mail-Composer-send",
    "input[type='file']",
    ".o_select_file_button",
    ".o_button_upload_bill",
    // Duplicate, archive and delete
    ".o_menu_item:has(.fa-clone, .fa-trash-o, .oi-archive, .oi-unarchive)",
].join(",");

const NEW_RECORD = ".o_form_status_indicator_new_record";
const RECORD =
    ".o_data_row .o_data_cell:not(.o_list_record_selector), .o_kanban_record:not(.o_kanban_ghost)";

const NUMBERS =
    ".o_field_monetary, .o_field_float, .o_field_integer, .o_field_percentage, .o_field_float_time";

const sleep = (ms) => new Promise((resolve) => browser.setTimeout(resolve, ms));

const isShown = (el) => Boolean(el?.isConnected && el.getBoundingClientRect().height);

const query = (selector) => [...document.querySelectorAll(selector)].filter(isShown);

function type(input, text) {
    input.focus();
    input.value = text;
    input.dispatchEvent(new InputEvent("input", { bubbles: true }));
}

function change(input) {
    input.dispatchEvent(new Event("change", { bubbles: true }));
    input.blur();
}

/** A record that is not in the database yet, or a dialog. */
function isDraft(el) {
    return Boolean(
        el?.closest(".o_kanban_quick_create, .modal, .o_search_bar_menu") ||
            document.querySelector(NEW_RECORD)
    );
}

/** What a user would press: the cell of a line, the control of a field. */
function pressable(el) {
    if (el.matches(".o_data_row")) {
        return el.querySelector(".o_data_cell") || el;
    }
    const inside = el.matches(".o_field_widget, .o_radio_item");
    return (inside && el.querySelector("input, a, button")) || el;
}

export class GuidePlayer {
    constructor(env, { frog_guide: engine, phyllobit_assistant: assistant }) {
        this.engine = engine;
        this.assistant = assistant;
    }

    /**
     * @param {string} code
     * @param {Object} [options]
     * @param {"teach"|"take"} [options.mode]
     * @param {Object} [options.values] step → what to write in its field
     * @param {Object} [options.answers] step → number of the answer to choose
     * @param {boolean} [options.write] press also what saves, confirms or sends
     * @param {string[]} [options.windows] buttons that only open a window
     * @param {Object} [options.presses] step → function that says what to press in it, when
     *   the frog points at a whole area
     * @param {string} [options.from] step where it starts, on the screen that is open
     * @returns {Promise<Object>} the steps that were done, and why it stopped
     */
    async play(code, options = {}) {
        const { mode = "teach", values = {}, answers = {}, write = false } = options;
        const { windows = [], presses = {}, from = "" } = options;
        const { engine } = this;
        const report = { code, mode, ok: false, stopped: "", steps: [] };
        if (from) {
            await this.assistant.load();
            const guide = this.assistant.byCode.get(code);
            engine.start(guide, { mode, position: guide.steps.findIndex(({ id }) => id === from) });
        } else {
            await this.assistant.play(code, mode);
        }
        if (!engine.state.running) {
            report.stopped = "not available";
            return report;
        }
        let last = null;
        for (let count = 0; count < 150; count++) {
            const { state } = engine;
            const key = await this.waitForStep(last);
            if (state.phase === "end") {
                report.ok = true;
                report.stopped = "end";
                engine.leave();
                return report;
            }
            const id = engine.step?.id;
            const where = state.phase === "step" ? engine.el : null;
            report.steps.push(`${id}${engine.opening ? ` (${engine.opening})` : ""}`);
            if (!key || ["lost", "away", "aside"].includes(state.phase)) {
                report.stopped = `${state.phase || "stuck"} at ${id}: ${engine.step?.target}`;
                return report;
            }
            const isWindow = windows.some((name) => where?.closest(`button[name="${name}"]`));
            // A line of a new record: its dialog only gives it to the form behind.
            const isLine = engine.opening === "finish" && document.querySelector(NEW_RECORD);
            const isWriting = where && (where.closest(WRITES) || asksForFile(where));
            const writes = !isWindow && !isLine && isWriting;
            if (!write && writes && engine.step.wait !== "next") {
                report.ok = true;
                report.stopped = `the user presses ${id}`;
                return report;
            }
            last = key;
            const { step } = engine;
            if (!write && step.wait === "value" && !engine.opening && !isDraft(where)) {
                // Leaving a record that exists would save the change.
                engine.next();
                continue;
            }
            await this.act(step, where, { values, answers, presses });
            if (step.type === "navigate") {
                last = await this.pressAgain(where, key);
            }
        }
        report.stopped = "it never ends";
        return report;
    }

    /** Waits until the frog is in a new place, or in the same one with something else. */
    async waitForStep(last) {
        const { engine } = this;
        const until = Date.now() + TIMEOUT;
        while (Date.now() < until) {
            const { phase, turn } = engine.state;
            const key = `${engine.step?.id}:${turn}:${Boolean(engine.opening)}`;
            if (phase === "end" || (phase !== "moving" && key !== last)) {
                await sleep(POLL);
                return key;
            }
            await sleep(POLL);
        }
        return null;
    }

    /** The answer to an older click can close a menu that has just opened. */
    async pressAgain(el, key) {
        const until = Date.now() + 6000;
        while (this.engine.el === el && el?.isConnected) {
            if (Date.now() > until) {
                return null;
            }
            await sleep(POLL);
        }
        return key;
    }

    async act(step, el, { values, answers, presses }) {
        const { engine } = this;
        if (step.type === "ask") {
            engine.choose(step.options[answers[step.id] || 0]);
        } else if (engine.state.canNext) {
            engine.next();
        } else if (step.wait === "value" && !engine.opening && el) {
            await this.fill(el, values[step.id]);
            if (engine.step === step && engine.state.canNext) {
                engine.next();
            }
        } else if (engine.opening === "choose") {
            press(el.querySelector(RECORD));
        } else if (el) {
            press(presses[step.id]?.() || pressable(el));
        }
    }

    async fill(el, value) {
        const field = el.closest(".o_field_widget") || el;
        const select = field.matches("select") ? field : field.querySelector("select");
        const radio = field.querySelector("input[type='radio']");
        const tick = field.querySelector("input[type='checkbox']");
        // The name of a contact also has a list, but it is a text.
        const isText = field.matches(".o_field_field_partner_autocomplete");
        const search = !isText && field.querySelector(".o-autocomplete input");
        // On a phone it opens a window with the records.
        const window = field.querySelector(".o_input_dropdown > input[readonly]");
        const date = field.querySelector(".o_datetime_input");
        const line = field.querySelector(".o_field_x2many_list_row_add a");
        if (select) {
            const options = [...select.options].filter((option) => !/^(false|"")?$/.test(option.value));
            select.value = value || options[0].value;
            select.dispatchEvent(new Event("change", { bubbles: true }));
        } else if (radio || tick) {
            (radio || tick).click();
        } else if (window) {
            press(window);
        } else if (search) {
            await this.chooseIn(search, value);
        } else if (date) {
            date.focus();
            date.click();
            await this.clickFirst(".o_datetime_picker .o_date_item_cell.o_today");
        } else if (line) {
            line.click();
        } else {
            const input = field.matches("input, textarea")
                ? field
                : field.querySelector("input:not([type='file']), textarea");
            if (input) {
                type(input, value || (field.matches(NUMBERS) ? "1" : "Test"));
                change(input);
            }
        }
    }

    async chooseIn(input, value = "") {
        input.focus();
        input.click();
        if (value) {
            type(input, value);
            // The search of Odoo waits for the end of the writing.
            await sleep(600);
        }
        const option =
            ".o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option, .o_m2o_no_result, .o_m2o_start_typing) a:not(.o_loading)";
        await this.clickFirst(option);
    }

    async clickFirst(selector) {
        const until = Date.now() + 8000;
        while (Date.now() < until) {
            const [el] = query(selector);
            if (el) {
                el.click();
                return true;
            }
            await sleep(POLL);
        }
        return false;
    }
}

export const guidePlayerService = {
    dependencies: ["frog_guide", "phyllobit_assistant"],
    start(env, services) {
        return new GuidePlayer(env, services);
    },
};

registry.category("services").add("frog_guide_player", guidePlayerService);
