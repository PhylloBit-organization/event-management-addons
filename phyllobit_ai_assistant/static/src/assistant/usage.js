import { rpc } from "@web/core/network/rpc";

// It is said once: an error of the usage must never get in the way of a guide.
const tell = (event, runId, values) =>
    rpc("/phyllobit_ai/run", { event, run_id: runId, values }, { silent: true }).catch(() => false);

/**
 * What the assistant writes down of a guide: that it starts, how it ends and whether it
 * was useful. Two short calls for each guide, that nobody waits for.
 */
export class Usage {
    constructor(engine, state) {
        this.engine = engine;
        this.screenOf = () => [state.screen.model, state.screen.view].filter(Boolean).join("/");
        const on = (name, handler) =>
            engine.bus.addEventListener(name, ({ detail }) => handler(detail));
        on("started", (detail) => this.start(detail));
        on("lost", ({ data, step }) => (data.lost = step));
        on("finished", ({ data }) => this.end(data, "finished"));
        on("left", ({ data, step }) => this.end(data, "left", step));
    }

    start({ code, data }) {
        if (data.isTrial) {
            // Whoever writes the guides tries them many times: that is not using them.
            return;
        }
        const { name, mode } = this.engine.state;
        const values = { code, name, mode, screen: this.screenOf() };
        // The guide does not wait for its number; what comes later does.
        data.run = tell("start", null, values).then((id) => {
            data.id = id;
            this.engine.save();
            return id;
        });
    }

    async end(data, state, step = "") {
        const id = data.id || (await data.run);
        if (id) {
            tell("end", id, { state, step, lost: data.lost || "" });
        }
    }

    /** «Was this useful?», when a guide ends. */
    async rate(data, rating, comment = "") {
        const id = data.id || (await data.run);
        if (id) {
            tell("rate", id, { rating, comment });
        }
    }
}
