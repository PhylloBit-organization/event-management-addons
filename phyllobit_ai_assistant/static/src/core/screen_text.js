/**
 * What the AI gets of the open screen: the names of its parts and what the assistant
 * itself has written in them, never what the user has. Pure functions, tested in
 * tests_local.
 */

const MAX_PARTS = 150;
// An amount or a count, with its currency: «3», «12.500,00 €», «$ 40».
const FIGURES = /[$€£¥]?\s*[-−+]?\d[\d.,\s]*\s*(%|[$€£¥]|[A-Z]{3}\b)?/g;

/** «3 Invoices» → «Invoices». */
export function withoutFigures(text) {
    return String(text ?? "")
        .replace(FIGURES, " ")
        .replace(/\s+/g, " ")
        .trim();
}

/** What can be written in a field, and what the assistant has written there before. */
function toWrite({ name, domain = [], columns = [], value = "", rows = [] }) {
    return { name, domain, columns, value, rows };
}

/**
 * @param {Object} screen what ScreenReader has read
 * @param {string} app the name of the app that is open
 */
export function forTheAi(screen, app = "") {
    const isRecord = screen.view === "form" && !screen.dialog;
    return {
        app,
        action: screen.place,
        model: screen.model,
        view: screen.view,
        // Only its number: the server reads the record as the user.
        res_id: screen.resId || 0,
        domain: screen.domain || [],
        // The title of a record is its name: a person, a customer…
        title: isRecord ? screen.place : withoutFigures(screen.title),
        isNew: screen.isNew,
        dialog: screen.dialog,
        parts: screen.parts.slice(0, MAX_PARTS).map((part) => {
            const { ref, kind, help = "", brief, label, type = "", tab } = part;
            return {
                ref,
                kind,
                label: brief ?? (kind === "field" ? label : withoutFigures(label)),
                help,
                type,
                tab: tab ? withoutFigures(tab.label) : "",
                required: Boolean(part.required),
                empty: Boolean(part.empty),
                readonly: Boolean(part.readonly),
                active: Boolean(part.active),
                write: Boolean(part.write),
                ...(part.canWrite ? toWrite(part) : {}),
            };
        }),
    };
}
