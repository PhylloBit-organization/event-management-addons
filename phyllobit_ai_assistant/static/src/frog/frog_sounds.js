import { browser } from "@web/core/browser/browser";

/**
 * The sounds of the frog. They are made here, with a few notes, so there is no file to
 * load: {at, from, to, last} in seconds and in hertz.
 */
const SOUNDS = {
    hello: [
        { from: 392, last: 0.12 },
        { at: 0.1, from: 523, last: 0.2 },
    ],
    // A drop of water
    hop: [{ from: 260, to: 560, last: 0.12 }],
    done: [
        { from: 523, last: 0.14 },
        { at: 0.1, from: 659, last: 0.14 },
        { at: 0.2, from: 784, last: 0.14 },
        { at: 0.3, from: 1047, last: 0.34 },
    ],
    lost: [
        { from: 330, last: 0.16 },
        { at: 0.14, from: 262, last: 0.26 },
    ],
};
const VOLUME = 0.07;
const RISE = 0.012;

export class FrogSounds {
    /** @param {"hello"|"hop"|"done"|"lost"} name */
    play(name) {
        // The browser keeps a page in silence until its user has pressed something.
        const isAllowed = browser.navigator.userActivation?.hasBeenActive;
        if (!browser.AudioContext || !isAllowed || document.hidden) {
            return;
        }
        this.context ??= new browser.AudioContext();
        for (const note of SOUNDS[name]) {
            this.playNote(note);
        }
    }

    playNote({ at = 0, from, to = from, last }) {
        const { context } = this;
        const start = context.currentTime + at;
        const end = start + last;
        const tone = context.createOscillator();
        const volume = context.createGain();
        tone.frequency.setValueAtTime(from, start);
        tone.frequency.exponentialRampToValueAtTime(to, end);
        // It comes and goes softly: a sound that is cut makes a click.
        volume.gain.setValueAtTime(0, start);
        volume.gain.linearRampToValueAtTime(VOLUME, start + RISE);
        volume.gain.exponentialRampToValueAtTime(0.0001, end);
        tone.connect(volume).connect(context.destination);
        tone.start(start);
        tone.stop(end);
    }
}
