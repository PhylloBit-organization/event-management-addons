import { _t } from "@web/core/l10n/translation";

/**
 * The tour of any screen: a guide that is made at the moment with what the screen has,
 * without the AI. It is how the assistant helps in a module that has no guides.
 */

export const TOUR = "screen";
export const SHOWN = "shown";
export const REVIEW = "review";

const MAX_REQUIRED = 5;
const MAX_MISSING = 3;
const SAVE = ".o_form_button_save";
/** A form with nothing left to save: its buttons to save and to discard are hidden. */
const SAVED = ".o_form_view:not(:has(.o_form_status_indicator_buttons:not(.invisible)))";
const MAX_NAMES = 4;

/** «A, B, C», or «A, B, C and more» when they do not fit. */
function listOf(names) {
    const all = [...new Set(names)].filter(Boolean).map((name) => `**${name}**`);
    const text = all.slice(0, MAX_NAMES).join(", ");
    return all.length > MAX_NAMES ? _t("%s and more", text) : text;
}

/** What the guide is called: the usage does not keep the names of the records. */
const nameOf = ({ view, title, place }) =>
    (view === "form" ? place : title) || _t("This screen");

const sentence = (text) => (/[.!?…]$/.test(text) ? text : `${text}.`);

/** What is in a closed tab is shown after opening it. */
function pointAt(part, text, more = {}) {
    const open = part.tab ? [part.tab.selector] : [];
    return { type: "point", target: [part.selector], open, text, wait: "next", ...more };
}

/** What each special part of a screen is for (see REGIONS in screen.js). */
function tourOfRegions(of) {
    const texts = {
        apps: _t("These are your apps. Press one to open it."),
        home_search: _t("Type the name of any menu here and open it with **Enter**."),
        summary: _t("And here you can see at a glance how things are going."),
        home_customize: _t("Choose what you want to see on your home screen."),
        side: _t("Choose what you want to see on this side."),
        days: _t("Go to another day here, or switch between day, week and month."),
        agenda: _t("Press an event to open it, or a free slot to add a new one."),
        calendars: _t("Choose whose calendars you see on this side."),
        channels: _t("Here are your channels and direct messages. Press one to open it."),
        messages: _t("Messages appear here, with the latest at the bottom."),
        write: _t("Write here and press **Enter**. Type **@** and a name to notify that person."),
        sections: _t("Each app has its settings here."),
    };
    return Object.entries(texts).flatMap(([kind, text]) =>
        of(kind).map((part) => pointAt(part, text))
    );
}

function tourOfForm(screen, of) {
    const steps = [];
    const [status] = of("status");
    if (status) {
        steps.push(pointAt(status, _t("This bar shows its stage: now, **%s**.", status.label)));
    }
    const buttons = of("button").filter((part) => part.selector && part.label);
    if (buttons.length) {
        const main = buttons.find((part) => part.main) || buttons[0];
        const names = listOf(buttons.map((part) => part.label));
        const text = _t("These buttons move it forward: %s. Pressing them is always up to you.", names);
        steps.push(pointAt(main, text));
    }
    const [folded] = of("folded");
    if (folded) {
        steps.push(pointAt(folded, _t("This record's buttons are in this menu.")));
    }
    const missing = of("field").filter((part) => part.required && part.empty);
    for (const field of missing.slice(0, MAX_REQUIRED)) {
        const what = _t("**%s** is required.", field.label);
        steps.push(pointAt(field, field.help ? `${what} ${sentence(field.help)}` : what));
    }
    const links = of("link");
    if (links.length) {
        const names = listOf(links.map((part) => part.label.replace(/^[\d.,\s]+/, "")));
        steps.push(pointAt(links[0], _t("These buttons open what is linked to it: %s.", names)));
    }
    const tabs = of("tab");
    if (tabs.length > 1) {
        const names = listOf(tabs.map((part) => part.label));
        steps.push(pointAt(tabs[0], _t("The rest is in these tabs: %s.", names)));
    }
    const [chatter] = of("chatter");
    if (chatter) {
        const text = _t("And here is its history: messages, notes and activities.");
        steps.push(pointAt(chatter, text));
    }
    return steps;
}

function tourOfList(screen, of) {
    const steps = [];
    const [facet] = of("facet");
    if (facet) {
        const text = _t("Right now you only see **%s**. Press its **×** to see everything.", facet.label);
        steps.push(pointAt(facet, text));
    }
    const [grouped] = of("grouped");
    if (grouped) {
        const text = _t(
            "It's grouped by **%s**. Press its **×** to see a single list.",
            grouped.label
        );
        steps.push(pointAt(grouped, text));
    }
    const [search] = of("search");
    if (search) {
        const text = _t("Type what you're looking for here and press **Enter**.");
        steps.push(pointAt(search, text));
    }
    const [filters] = of("filters");
    if (filters) {
        const text = _t("Use this arrow to filter, group and save your searches.");
        steps.push(pointAt(filters, text));
    }
    const [views] = of("views");
    if (views) {
        const names = listOf(views.label.split(", "));
        steps.push(pointAt(views, _t("Switch between views here: %s.", names)));
    }
    const [measures] = of("measures");
    if (measures) {
        steps.push(pointAt(measures, _t("Choose here what to add up.")));
    }
    const buttons = of("button");
    if (buttons.length) {
        const names = listOf(buttons.map((part) => part.label));
        steps.push(pointAt(buttons[0], _t("What else you can do here: %s.", names)));
    }
    const [total] = of("total");
    if (total) {
        steps.push(pointAt(total, _t("And here are the totals for what you see.")));
    }
    const [record] = of("record");
    if (record) {
        const text =
            screen.view === "list"
                ? _t("Press a row to open it and see all its details.")
                : _t("Press a card to open it and see all its details.");
        steps.push(pointAt(record, text));
    }
    const [newButton] = of("new");
    if (newButton) {
        const text = _t("And **%s** starts one from scratch.", newButton.label);
        steps.push(pointAt(newButton, text));
    }
    return steps;
}

/**
 * @param {Object} screen what ScreenReader has read
 * @param {Object[]} [others] guides of the same screen, to offer them at the end
 * @returns {Object} a guide in the format of the engine
 */
export function buildTour(screen, others = []) {
    const of = (kind) => screen.parts.filter((part) => part.kind === kind);
    const isForm = screen.view === "form";
    const steps = [
        ...tourOfRegions(of),
        ...(isForm ? tourOfForm(screen, of) : tourOfList(screen, of)),
        ...of("finish").map((part) =>
            pointAt(part, _t("When it's ready, finish with **%s**.", part.label))
        ),
    ];
    const title = screen.title;
    let hello = _t("This is **%s**. I'll show you its main parts.", title);
    if (!title) {
        hello = _t("I'll show you the main parts of this screen.");
    } else if (isForm && screen.isNew) {
        hello = _t("This record is new: nothing is kept until you save it.");
    }
    let end = _t("That's the main part of this screen.");
    if (others.length === 1) {
        end = _t("That's the main part. Shall we go on with this guide?");
    } else if (others.length) {
        end = _t("That's the main part. Shall we go on with one of these?");
    }
    return {
        code: TOUR,
        name: nameOf(screen),
        temporary: true,
        steps: [
            { type: "say", text: hello },
            ...steps,
            {
                type: "end",
                text: end,
                options: others.map(({ name, code }) => ({ label: name, goto_guide: code })),
            },
        ],
    };
}

/**
 * What the AI wants to show on the screen that it has been told about. The user goes from
 * one part to the next: the frog only points, it presses nothing.
 *
 * @param {Object} screen what ScreenReader read when the user asked
 * @param {{ref: string, text: string}[]} steps
 * @returns {Object|null} a guide in the format of the engine
 */
export function buildSteps(screen, steps) {
    const parts = new Map(screen.parts.map((part) => [part.ref, part]));
    const shown = steps.filter(({ ref }) => parts.has(ref));
    if (!shown.length) {
        return null;
    }
    return {
        code: SHOWN,
        name: nameOf(screen),
        temporary: true,
        source: "ai",
        steps: [
            ...shown.map(({ ref, text }) => pointAt(parts.get(ref), text, { user_only: true })),
            { type: "end", text: _t("That's everything I wanted to show you.") },
        ],
    };
}

/**
 * What the assistant has written in a form: what is still missing and the button that
 * saves it, which only the user presses.
 *
 * @param {Object} screen what ScreenReader has read, with it already written
 */
export function buildReview(screen) {
    const missing = screen.parts.filter(({ canWrite, required, empty }) => canWrite && required && empty);
    const answer = screen.dialog
        ? { wait: "disappear", wait_for: [".modal"] }
        : { wait: "appear", wait_for: [SAVED] };
    return {
        code: REVIEW,
        name: nameOf(screen),
        temporary: true,
        source: "ai",
        steps: [
            ...missing.slice(0, MAX_MISSING).map((field) =>
                pointAt(field, _t("**%s** is still missing: please fill it in.", field.label), {
                    wait: "value",
                    user_only: true,
                })
            ),
            {
                type: "point",
                target: [screen.dialog ? `.modal .modal-footer ${SAVE}` : SAVE],
                text: _t(
                    "Everything is written, but not saved. Review it and save it here. If you don't want it, discard it with the **×** next to it."
                ),
                user_only: true,
                review: true,
                goto: "saved",
                otherwise: "left",
                ...answer,
            },
            {
                id: "saved",
                type: "end",
                // An existing record, or a window, looks the same after discarding it.
                text:
                    screen.isNew && !screen.dialog
                        ? _t("It's saved. If you need anything else, I'm here.")
                        : _t("There's nothing left to save. If you need anything else, I'm here."),
            },
            {
                id: "left",
                type: "end",
                mood: "talking",
                text: _t("You have left the form. If you need it again, ask me and I'll prepare it."),
            },
        ],
    };
}

/** The way to a menu: the frog opens it with the user, and offers the tour of its screen. */
export function buildWay({ code, name, xmlid }) {
    return {
        code,
        name,
        temporary: true,
        start: { menu: xmlid },
        steps: [
            { type: "navigate", menu: xmlid },
            {
                type: "end",
                text: _t("Here it is: **%s**.", name),
                options: [{ label: _t("Show me this screen"), goto_guide: TOUR }],
            },
        ],
    };
}
