/**
 * The numbers of the overview. Pure functions, tested in tests_local.
 */

// Times 1, 10, 100…: the numbers that are easy to read in a scale.
const CLEAN = [1, 2, 3, 4, 5, 6, 8, 10];

/** The top of the scale of some columns: a clean number whose half is also whole. */
export function topOf(numbers) {
    const highest = Math.max(4, ...numbers);
    const unit = 10 ** Math.floor(Math.log10(highest));
    return CLEAN.map((clean) => clean * unit).find((top) => top >= highest && top % 2 === 0);
}

/** How many there are of all the kinds: ``{kind: number}``. */
export function sumOf(kinds) {
    return Object.values(kinds).reduce((sum, number) => sum + number, 0);
}

/** A part of a whole, from 0 to 1. Of nothing there is no part. */
export function shareOf(part, whole) {
    return whole ? (part || 0) / whole : null;
}

/** How much it has grown, from -1 on. From nothing it cannot be said. */
export function changeOf(now, before) {
    return before ? (now - before) / before : null;
}

/** The columns with a day under them: all of a week; or the first, the middle and the last. */
export function daysToSay(count) {
    if (count <= 7) {
        return Array.from({ length: count }, (_, index) => index);
    }
    return [0, Math.floor((count - 1) / 2), count - 1];
}
