/**
 * The JSON of a guide and of its texts. Pure functions, tested in tests_local.
 */

const asList = (value) => {
    if (Array.isArray(value)) {
        return value.filter(Boolean);
    }
    return String(value || "")
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean);
};

const WAITS = { navigate: "screen", point: "click", auto: "click", say: "next", ask: "choose" };

/** A step with all its keys: a guide can come from the catalog, the AI or a recording. */
export function completeStep(step, index) {
    const type = step.type || "point";
    return {
        ...step,
        id: step.id || `step_${index + 1}`,
        type,
        text: step.text || "",
        target: asList(step.target),
        open: asList(step.open),
        wait: step.wait || WAITS[type] || "",
        wait_for: asList(step.wait_for),
        menu: step.menu || "",
        action: step.action || "",
        goto: step.goto || "",
        otherwise: step.otherwise || "",
        auto_allowed: Boolean(step.auto_allowed) && !step.user_only,
        user_only: Boolean(step.user_only),
        optional: Boolean(step.optional || step.otherwise),
        options: step.options || [],
    };
}

export function completeGuide(guide) {
    return {
        ...guide,
        start: guide.start || {},
        models: guide.models || [],
        views: guide.views || [],
        steps: (guide.steps || []).map(completeStep),
    };
}

/** The guides of a screen: first the ones about its records, then the ones for any. */
export function guidesFor(guides, { model, view }) {
    const isGeneral = (guide) => Number(!guide.models.length);
    const isHere = ({ models, views }) =>
        (models.length ? models.includes(model) : views.length > 0) &&
        (!views.length || views.includes(view));
    return guides
        .filter(isHere)
        .sort((a, b) => isGeneral(a) - isGeneral(b) || a.sequence - b.sequence);
}

/**
 * The steps that are left from each one, by its longest way: a guide with branches does
 * not go through all of them, and the number that the user reads never goes back.
 *
 * @param {Object[]} steps complete steps
 * @returns {number[]} each one counts itself, and the ends count nothing
 */
export function stepsLeft(steps) {
    const places = new Map(steps.map((step, index) => [step.id, index]));
    const left = [];
    const count = (index, way) => {
        const step = steps[index];
        if (!step || step.type === "end" || way.includes(index)) {
            return 0;
        }
        if (left[index] === undefined) {
            const isChoice = step.type === "ask" && step.options.length;
            const names = isChoice ? step.options.map((option) => option.goto) : [step.goto];
            if (step.otherwise) {
                names.push(step.otherwise);
            }
            const ways = names.map((name) => places.get(name) ?? index + 1);
            left[index] = 1 + Math.max(...ways.map((next) => count(next, [...way, index])));
        }
        return left[index];
    };
    return steps.map((_step, index) => count(index, []));
}

const ITEM = /^\s*(?:[-•*]|(\d{1,2})[.)])\s+(?=\S)/;

/**
 * An answer of the AI as its paragraphs and its lists, for the templates.
 *
 * @returns {Object[]} {kind: "text", lines: [text]}, {kind: "list", lines} or
 *   {kind: "steps", lines, start}: start is the number of the first one
 */
export function blocks(text) {
    const result = [];
    let isBroken = true;
    for (const line of String(text ?? "").split("\n")) {
        if (!line.trim()) {
            isBroken = true;
            continue;
        }
        const item = ITEM.exec(line);
        const kind = item ? (item[1] ? "steps" : "list") : "text";
        const last = result.at(-1);
        const said = line.replace(ITEM, "").trim();
        // There can be blank lines between the items of a list.
        if (last?.kind === kind && !(isBroken && kind === "text")) {
            last.lines.push(said);
        } else {
            result.push({ kind, lines: [said], ...(item?.[1] ? { start: Number(item[1]) } : {}) });
        }
        isBroken = false;
    }
    return result;
}

/** Pieces of a text with **bold**, for the templates (never as HTML). */
export function pieces(text) {
    return String(text ?? "")
        .split(/(\*\*[^*]+\*\*)/)
        .filter(Boolean)
        .map((piece) =>
            piece.startsWith("**") && piece.length > 4
                ? { text: piece.slice(2, -2), strong: true }
                : { text: piece, strong: false }
        );
}
