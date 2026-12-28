import { jumpPath } from "../core/geometry";

const CROUCH = 110;
const LANDING = 180;

const transformOf = ({ x, y, scale }) => `translate(${x}px, ${y}px) scale(${scale})`;

/**
 * Moves the frog over the window with the Web Animations API: it crouches, jumps
 * in an arc and lands. It knows nothing of guides nor of its drawing.
 */
export class FrogMover {
    /**
     * @param {HTMLElement} el what moves, with its origin in its upper left corner
     * @param {HTMLElement} body its drawing, which stretches when it jumps
     */
    attach(el, body) {
        this.el = el;
        this.body = body;
        this.at = null;
        this.animations = [];
    }

    /** Puts the frog in a place, without moving through the way. */
    put(place) {
        this.at = place;
        this.el.style.transform = transformOf(place);
    }

    /** Where it is now, also in the middle of a jump. */
    current() {
        if (!this.isMoving) {
            return this.at;
        }
        const matrix = new DOMMatrix(getComputedStyle(this.el).transform);
        return { x: matrix.e, y: matrix.f, scale: matrix.a };
    }

    get isMoving() {
        return this.animations.some((animation) => animation.playState === "running");
    }

    stop() {
        for (const animation of this.animations) {
            animation.cancel();
        }
        this.animations = [];
    }

    /**
     * @param {{x: number, y: number, scale: number}} to
     * @param {boolean} [quiet] without the jump: it fades in its new place
     * @returns {Promise<boolean>} false when another movement interrupted it
     */
    async go(to, quiet = false) {
        const from = this.current();
        this.stop();
        this.put(to);
        if (!from) {
            return true;
        }
        const far = Math.hypot(to.x - from.x, to.y - from.y);
        if (quiet) {
            this.animations = [
                this.el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240 }),
            ];
        } else if (far < 60) {
            this.animations = [
                this.el.animate([{ transform: transformOf(from) }, { transform: transformOf(to) }], {
                    duration: 200,
                    easing: "ease-out",
                }),
            ];
        } else {
            this.animations = this.jump(from, to);
        }
        try {
            await this.animations[0].finished;
            return true;
        } catch {
            return false;
        }
    }

    jump(from, to) {
        const { path, duration } = jumpPath(from, to);
        const last = path.length - 1;
        const way = path.map(({ x, y }, index) => ({
            transform: transformOf({
                x,
                y,
                scale: from.scale + ((to.scale - from.scale) * index) / last,
            }),
        }));
        const total = CROUCH + duration + LANDING;
        const stretch = [
            [0, "scale(1, 1)"],
            [CROUCH * 0.8, "scale(1.12, 0.8)"],
            [CROUCH + duration * 0.2, "scale(0.93, 1.1)"],
            [CROUCH + duration * 0.94, "scale(0.97, 1.05)"],
            [CROUCH + duration + LANDING * 0.35, "scale(1.13, 0.82)"],
            [total, "scale(1, 1)"],
        ].map(([at, transform]) => ({ offset: at / total, transform, easing: "ease-out" }));
        return [
            this.el.animate(way, { duration, delay: CROUCH, fill: "backwards" }),
            this.body.animate(stretch, { duration: total }),
        ];
    }
}
