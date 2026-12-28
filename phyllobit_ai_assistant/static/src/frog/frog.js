import { Component, useEffect, useExternalListener, useRef } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";

/** The moods the drawing must have: a new design of the frog keeps this list. */
export const MOODS = [
    "idle",
    "sleeping",
    "hello",
    "jumping",
    "pointing",
    "talking",
    "thinking",
    "celebrating",
    "confused",
];

// The hand of the arm that points is drawn a little higher than its shoulder.
const DRAWN = 12;
const HIGHEST = 40;
const LOWEST = -52;
// The eyes follow the pointer this often (ms), and look straight ahead after a while.
const LOOK_EVERY = 90;
const LOOK_FOR = 4000;
// From this distance (px) the eyes are at their end.
const LOOK_FAR = 420;

const between = (value, min, max) => Math.max(min, Math.min(value, max));

/**
 * The drawing of the frog, and only it: where it is and what it does is decided by
 * the assistant. It is a puppet: the pieces of one image (scripts/build_frog_sprite.py)
 * that frog.scss places and moves. To change the design, build that image again, or
 * replace this component and keep its props.
 */
export class Frog extends Component {
    static template = "phyllobit_ai_assistant.Frog";
    static props = {
        mood: { type: String, validate: (mood) => MOODS.includes(mood) },
        // Degrees of the arm that points: 0 = to its side, 90 = down.
        angle: { type: Number, optional: true },
        looksLeft: { type: Boolean, optional: true },
        // It talks for longer with a longer text (letters).
        letters: { type: Number, optional: true },
        // Changes with every step, so the same mood starts again.
        beat: { type: Number, optional: true },
        // Its eyes follow the pointer
        curious: { type: Boolean, optional: true },
    };
    static defaultProps = { angle: 0, looksLeft: true, letters: 60, beat: 0, curious: false };

    setup() {
        this.rootRef = useRef("root");
        this.lookedAt = 0;
        useExternalListener(window, "pointermove", (ev) => this.onPointerMove(ev), {
            passive: true,
        });
        useEffect(
            (curious) => {
                if (!curious) {
                    this.look(0, 0);
                }
                return () => browser.clearTimeout(this.lookTimer);
            },
            () => [this.props.curious]
        );
    }

    get classes() {
        const { mood, looksLeft, beat } = this.props;
        return [
            "o_frog",
            `o_frog_${mood}`,
            looksLeft ? "" : "o_frog_right",
            beat % 2 ? "o_frog_odd" : "",
        ].join(" ");
    }

    get style() {
        const { angle, letters } = this.props;
        const arm = between(-(angle + DRAWN), LOWEST, HIGHEST);
        const words = between(Math.round(letters / 16), 3, 12);
        const aim = Math.sin((angle * Math.PI) / 180).toFixed(2);
        return `--frog-arm: ${arm}deg; --frog-aim: ${aim}; --frog-talk: ${words}`;
    }

    onPointerMove(ev) {
        const now = Date.now();
        if (!this.props.curious || now - this.lookedAt < LOOK_EVERY || !this.rootRef.el) {
            return;
        }
        this.lookedAt = now;
        const { x, y, width, height } = this.rootRef.el.getBoundingClientRect();
        const dx = ev.clientX - (x + width / 2);
        const dy = ev.clientY - (y + height * 0.15);
        const far = Math.max(Math.hypot(dx, dy), LOOK_FAR);
        this.look(dx / far, dy / far);
        browser.clearTimeout(this.lookTimer);
        this.lookTimer = browser.setTimeout(() => this.look(0, 0), LOOK_FOR);
    }

    look(x, y) {
        const style = this.rootRef.el?.style;
        style?.setProperty("--frog-look-x", x.toFixed(2));
        style?.setProperty("--frog-look-y", y.toFixed(2));
    }
}
