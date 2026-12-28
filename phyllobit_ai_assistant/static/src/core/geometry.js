/**
 * Where the frog, its bubble and its panel go on the screen. Pure functions in
 * pixels of the window, tested in tests_local. A box is {x, y, width, height}.
 */

// How high a hop takes the frog, for its size (frog.scss).
const HOP = 0.3;

export const right = (box) => box.x + box.width;
export const bottom = (box) => box.y + box.height;

export function clamp(value, min, max) {
    return Math.max(min, Math.min(value, Math.max(min, max)));
}

export function overlap(a, b) {
    const width = Math.min(right(a), right(b)) - Math.max(a.x, b.x);
    const height = Math.min(bottom(a), bottom(b)) - Math.max(a.y, b.y);
    return width > 0 && height > 0 ? width * height : 0;
}

/** The smallest box with all the others inside. */
export function union(boxes) {
    const x = Math.min(...boxes.map((box) => box.x));
    const y = Math.min(...boxes.map((box) => box.y));
    return {
        x,
        y,
        width: Math.max(...boxes.map(right)) - x,
        height: Math.max(...boxes.map(bottom)) - y,
    };
}

/**
 * The place at rest, beside what is already in that corner (the chat windows). When
 * there is no room beside them, it goes over them.
 */
export function restBeside(box, others, viewport, side = "right", gap = 10) {
    let place = box;
    const hits = () => others.filter((other) => overlap(place, other) > 0);
    for (let found = hits(); found.length; found = hits()) {
        const all = union(found);
        const x = side === "left" ? right(all) + gap : all.x - gap - box.width;
        if (x < gap || x + box.width > viewport.width - gap) {
            const above = union(others).y - gap - box.height;
            return { ...box, y: Math.max(gap, above) };
        }
        place = { ...place, x };
    }
    return place;
}

/** The light around a target: with some air and inside the window. */
export function spotBox(target, viewport, air = 6) {
    const x = clamp(target.x - air, 2, viewport.width - 4);
    const y = clamp(target.y - air, 2, viewport.height - 4);
    return {
        x,
        y,
        width: clamp(right(target) + air, x + 4, viewport.width - 2) - x,
        height: clamp(bottom(target) + air, y + 4, viewport.height - 2) - y,
    };
}

// In the drawing: how high its mouth is, and how high and far from the middle its shoulder.
export const MOUTH = 0.32;
const SHOULDER = { out: 0.17, y: 0.5 };

/** Degrees of the arm of the frog (0 = to its side, 90 = down) and its side. */
function aim(frog, target) {
    const middle = frog.x + frog.width / 2;
    const y = frog.y + frog.height * SHOULDER.y;
    const near = clamp(middle, target.x, right(target));
    const looksLeft =
        near < middle - 1 || (near <= middle + 1 && target.x + target.width / 2 < middle);
    const x = middle + frog.width * SHOULDER.out * (looksLeft ? -1 : 1);
    const dx = clamp(x, target.x, right(target)) - x;
    const dy = clamp(y, target.y, bottom(target)) - y;
    // A target over its head is at its side for the arm.
    const angle = Math.round((Math.atan2(dy, Math.max(looksLeft ? -dx : dx, 0)) * 180) / Math.PI);
    return { looksLeft, angle: clamp(angle, -90, 90) };
}

function besideFrog(frog, bubble, viewport, margin, onRight) {
    const x = onRight ? right(frog) + 14 : frog.x - 14 - bubble.width;
    const y = clamp(
        frog.y + frog.height * MOUTH - bubble.height / 2,
        margin,
        viewport.height - margin - bubble.height
    );
    return { x, y, width: bubble.width, height: bubble.height };
}

/** A bubble higher than the frog does not climb over a target above or below it. */
function awayFrom(box, side, target, gap) {
    if (side === "bottom") {
        return { ...box, y: Math.max(box.y, bottom(target) + gap) };
    }
    if (side === "top") {
        return { ...box, y: Math.min(box.y, target.y - gap - box.height) };
    }
    return box;
}

function candidate(side, target, frog, bubble, viewport, gap, margin) {
    const size = { width: frog.width, height: frog.height };
    // On a wide target, near its beginning: where the user starts to read.
    const middle = target.x + Math.min(target.width / 2, 140);
    const row = target.y + Math.min(target.height / 2, 60);
    const maxX = viewport.width - margin - frog.width;
    const maxY = viewport.height - margin - frog.height;
    let box;
    if (side === "bottom") {
        box = { x: clamp(middle - frog.width / 2, margin, maxX), y: bottom(target) + gap };
    } else if (side === "top") {
        box = {
            x: clamp(middle - frog.width / 2, margin, maxX),
            y: target.y - gap - frog.height,
        };
    } else if (side === "right") {
        box = { x: right(target) + gap, y: clamp(row - frog.height / 2, margin, maxY) };
    } else {
        box = { x: target.x - gap - frog.width, y: clamp(row - frog.height / 2, margin, maxY) };
    }
    return { ...box, ...size };
}

/** Two boxes that touch, or almost. */
function isTogether(a, b, near = 14) {
    const wide = { ...a, x: a.x - near, y: a.y - near };
    wide.width = a.width + 2 * near;
    wide.height = a.height + 2 * near;
    return overlap(wide, b) > 0;
}

function inside(box, viewport, margin) {
    return (
        box.x >= margin - 0.5 &&
        box.y >= margin - 0.5 &&
        right(box) <= viewport.width - margin + 0.5 &&
        bottom(box) <= viewport.height - margin + 0.5
    );
}

/** On a phone the bubble sticks to the bottom (or to the top, if it hides the target). */
function docked({ target, viewport, frog, bubble, margin }) {
    const width = viewport.width - 2 * margin;
    const height = bubble.height;
    const low = viewport.height - margin - height;
    const hides = target && bottom(target) > low - frog.height && target.y > viewport.height / 2;
    const box = { x: margin, y: hides ? margin + frog.height - 10 : low, width, height };
    const size = { y: box.y - frog.height + 10, width: frog.width, height: frog.height };
    const left = { x: margin + 8, ...size };
    let frogBox = left;
    if (target) {
        // Under the target, or at the end of the bubble where it does not cover it.
        const last = viewport.width - margin - frog.width;
        const middle = target.x + target.width / 2 - frog.width / 2;
        const under = { ...left, x: clamp(middle, margin, last) };
        const places = [under, { ...left, x: last - 8 }, left];
        const least = Math.min(...places.map((place) => overlap(place, target)));
        frogBox = places.find((place) => overlap(place, target) === least);
    }
    return {
        side: "docked",
        frog: frogBox,
        bubble: box,
        bubbleOnRight: true,
        ...(target ? aim(frogBox, target) : { looksLeft: false, angle: 0 }),
    };
}

/**
 * The place of the frog and its bubble beside a target.
 *
 * @param {Object} params
 * @param {Object|null} params.target box of the element, null when there is none
 * @param {{width: number, height: number}} params.viewport
 * @param {{width: number, height: number}} params.frog
 * @param {{width: number, height: number}} params.bubble
 * @param {string[]} [params.sides] sides of the target, the best one first
 * @param {Object[]} [params.avoid] boxes that must stay in sight (an open list)
 * @param {Object} [params.home] box of the frog at rest, for the steps without target
 * @param {boolean} [params.compact] phone layout
 */
export function placeCompanion({
    target,
    viewport,
    frog,
    bubble,
    sides = ["bottom", "right", "left", "top"],
    avoid = [],
    home = null,
    compact = false,
    gap = 12,
    margin = 10,
}) {
    if (compact) {
        return docked({ target, viewport, frog, bubble, margin });
    }
    if (!target) {
        const box = home || {
            x: viewport.width - margin - frog.width,
            y: viewport.height - margin - frog.height,
            ...frog,
        };
        const onRight = box.x + frog.width / 2 < viewport.width / 2;
        return {
            side: "home",
            frog: box,
            bubble: besideFrog(box, bubble, viewport, margin, onRight),
            bubbleOnRight: onRight,
            looksLeft: !onRight,
            angle: 0,
        };
    }
    const options = [];
    const tryBeside = (anchor, extra) => (side, order) => {
        const frogBox = candidate(side, anchor, frog, bubble, viewport, gap, margin);
        for (const onRight of side === "left" ? [false, true] : [true, false]) {
            const beside = besideFrog(frogBox, bubble, viewport, margin, onRight);
            const box = awayFrom(beside, side, anchor, gap);
            let cost = extra + order * 10 + (onRight === (side !== "left") ? 0 : 2);
            if (!inside(frogBox, viewport, margin) || !inside(box, viewport, margin)) {
                cost += 1000;
            }
            const covers = overlap(box, target) + overlap(frogBox, target);
            cost += covers ? 400 : 0;
            for (const other of avoid) {
                cost += (overlap(box, other) + overlap(frogBox, other)) / 200;
            }
            options.push({ cost, side, onRight, frogBox, box });
        }
    };
    sides.forEach(tryBeside(target, 0));
    const lists = avoid.filter((box) => isTogether(box, target));
    if (lists.length) {
        // The list that the target has opened is part of it: beside both.
        sides.forEach(tryBeside(union([target, ...lists]), 4));
    }
    options.sort((a, b) => a.cost - b.cost);
    let chosen = options[0];
    if (chosen.cost >= 1000) {
        // The target takes most of the window: inside it, in its lower corner.
        const frogBox = {
            x: clamp(
                right(target) - frog.width - gap,
                margin,
                viewport.width - margin - frog.width
            ),
            y: clamp(
                bottom(target) - frog.height - gap,
                margin,
                viewport.height - margin - frog.height
            ),
            width: frog.width,
            height: frog.height,
        };
        const onRight = frogBox.x + frog.width / 2 < viewport.width / 2;
        chosen = {
            side: "inside",
            onRight,
            frogBox,
            box: besideFrog(frogBox, bubble, viewport, margin, onRight),
        };
        const middle = { x: target.x + target.width / 2, y: target.y + target.height / 2 };
        return {
            side: chosen.side,
            frog: frogBox,
            bubble: chosen.box,
            bubbleOnRight: onRight,
            ...aim(frogBox, { ...middle, width: 1, height: 1 }),
        };
    }
    return {
        side: chosen.side,
        frog: chosen.frogBox,
        bubble: chosen.box,
        bubbleOnRight: chosen.onRight,
        ...aim(chosen.frogBox, target),
    };
}

/**
 * The panel and the frog, which sits on its upper edge. The panel opens where the frog
 * was at rest and grows towards the side with more room.
 *
 * @param {Object} params
 * @param {Object} params.home box of the frog at rest
 * @param {{width: number, height: number}} params.viewport
 * @param {{width: number, height: number}} params.panel the size it would like
 * @param {number} params.size side of the frog on the panel
 * @param {boolean} [params.compact] phone layout: a sheet at the bottom
 * @returns {{panel: Object, frog: Object}}
 */
export function placePanel({ home, viewport, panel, size, compact = false, margin = 12 }) {
    // Its feet hang a little over the edge, and over its head there is room for a hop.
    const seat = Math.round(size * 0.9);
    const top = seat + Math.max(margin, Math.ceil(size * HOP));
    const width = compact ? viewport.width : Math.min(panel.width, viewport.width - 2 * margin);
    const height = compact
        ? Math.min(Math.round(viewport.height * 0.82), viewport.height - top)
        : Math.min(panel.height, viewport.height - top - margin);
    const onRight = home.x + home.width / 2 > viewport.width / 2;
    const x = compact
        ? 0
        : clamp(onRight ? right(home) - width : home.x, margin, viewport.width - margin - width);
    const y = compact
        ? viewport.height - height
        : clamp(bottom(home) - height, top, viewport.height - margin - height);
    return {
        panel: { x, y, width, height },
        frog: { x: x + 20, y: y - seat, width: size, height: size },
    };
}

/** Points of the jump between two places: a parabola higher the longer it is. */
export function jumpPath(from, to, points = 14) {
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const length = Math.hypot(dx, dy);
    const height = clamp(length * 0.32, 36, 170);
    const path = [];
    for (let index = 0; index <= points; index++) {
        const t = index / points;
        path.push({
            x: Math.round((from.x + dx * t) * 10) / 10,
            y: Math.round((from.y + dy * t - 4 * height * t * (1 - t)) * 10) / 10,
        });
    }
    return { path, length, duration: Math.round(clamp(380 + length * 0.42, 420, 820)) };
}
