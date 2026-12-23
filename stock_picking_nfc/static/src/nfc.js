/** @odoo-module **/
// Copyright 2026 Guiovany Abril
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { _t } from "@web/core/l10n/translation";

/**
 * Web NFC (NDEFReader) works only in Chrome for Android, on HTTPS, in the
 * top window. Elsewhere the dialogs offer to type the reference instead.
 */
export function nfcSupported() {
    return "NDEFReader" in window && window.isSecureContext;
}

/** "granted", "prompt", "denied" or "" when the browser cannot tell. */
export async function nfcPermission() {
    try {
        const status = await navigator.permissions.query({ name: "nfc" });
        return status.state;
    } catch {
        return "";
    }
}

/**
 * Text held by a tag: its first text record (what NFC Tools writes), else a
 * URL or a text/plain record. The text record comes without its language
 * code: Chrome gives it apart, in record.lang.
 */
export function tagText(message) {
    for (const record of message?.records || []) {
        try {
            if (record.recordType === "text") {
                return new TextDecoder(record.encoding || "utf-8").decode(record.data);
            }
            if (["url", "absolute-url"].includes(record.recordType)) {
                return new TextDecoder().decode(record.data);
            }
            if (record.recordType === "mime" && (record.mediaType || "").startsWith("text/")) {
                return new TextDecoder().decode(record.data);
            }
        } catch {
            // A record that cannot be decoded: try the next one.
        }
    }
    return "";
}

/** What to tell the person when NFC fails ("" when it was simply stopped). */
export function nfcErrorText(error) {
    switch (error?.name) {
        case "AbortError":
            return "";
        case "NotAllowedError":
            return _t(
                "Chrome may not use NFC. Tap the lock next to the address › Permissions › NFC › Allow, then try again."
            );
        case "NotSupportedError":
            return _t("NFC is off or this phone has no NFC. Turn it on in the phone settings.");
        case "NotReadableError":
            return _t("NFC is busy or blocked. Close other apps that use it and try again.");
        case "NetworkError":
            return _t("The tag moved away too soon. Hold it still until the phone vibrates.");
        case "InvalidStateError":
            return _t("NFC is already in use in another tab. Close it and try again.");
        default:
            return error?.message || _t("Unexpected NFC error.");
    }
}

/**
 * Listens to tags until stopped. onRead receives {text, serial} for each tag
 * held to the phone; onUnreadable is called for tags that are not NFC Forum
 * (NDEF) tags.
 */
export class NfcListener {
    constructor({ onRead, onUnreadable }) {
        this.onRead = onRead;
        this.onUnreadable = onUnreadable;
        this.controller = null;
    }

    async start() {
        this.stop();
        const controller = new AbortController();
        const reader = new window.NDEFReader();
        reader.addEventListener("reading", (event) => {
            this.onRead({ text: tagText(event.message), serial: event.serialNumber || "" });
        });
        reader.addEventListener("readingerror", () => this.onUnreadable?.());
        this.controller = controller;
        await reader.scan({ signal: controller.signal });
    }

    stop() {
        this.controller?.abort();
        this.controller = null;
    }
}

/**
 * Write `text` on the next tag held to the phone. The tag is read first, in
 * the same tap, to know what it said before and its serial number (the way
 * the Web NFC specification recommends).
 *
 * @returns {Promise<{serial: string, previous: string}>}
 */
export async function writeTag(text, signal) {
    const reader = new window.NDEFReader();
    await reader.scan({ signal });
    const tag = await new Promise((resolve, reject) => {
        const onAbort = () => reject(new DOMException("Aborted", "AbortError"));
        signal.addEventListener("abort", onAbort, { once: true });
        reader.addEventListener(
            "reading",
            (event) => {
                signal.removeEventListener("abort", onAbort);
                resolve({ serial: event.serialNumber || "", previous: tagText(event.message) });
            },
            { once: true }
        );
        reader.addEventListener(
            "readingerror",
            (event) => {
                // Not readable as NDEF (e.g. never formatted): writing formats it.
                signal.removeEventListener("abort", onAbort);
                resolve({ serial: event.serialNumber || "", previous: "" });
            },
            { once: true }
        );
    });
    try {
        await reader.write({ records: [{ recordType: "text", data: text, lang: "es" }] }, { signal });
    } catch (error) {
        // Tell writing errors apart: the tag was found, it is the tag that refuses.
        error.nfcWriting = true;
        throw error;
    }
    return tag;
}

/** What to tell the person when a tag could be read but not written. */
export function nfcWriteErrorText(error) {
    if (error?.nfcWriting && error.name === "NotAllowedError") {
        return _t("This tag is locked (read only): it cannot be written. Use another tag.");
    }
    if (error?.nfcWriting && error.name === "NotSupportedError") {
        return _t("This tag cannot hold NFC Forum text. Use an NTAG213 or similar tag.");
    }
    return nfcErrorText(error);
}

// Feedback: a vibration and a short tone, so the person need not look at the screen.

let audio = null;

/** Create the sound context during a tap, when the browser allows it. */
export function primeFeedback() {
    try {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        audio ||= AudioContext ? new AudioContext() : null;
        audio?.resume?.();
    } catch {
        audio = null;
    }
}

const VIBRATION = {
    ok: [60],
    done: [60, 50, 60, 50, 180],
    warn: [70, 70, 70],
    error: [220, 90, 220],
};
const TONES = {
    ok: [
        [988, 0.08],
        [1480, 0.12],
    ],
    done: [
        [784, 0.09],
        [988, 0.09],
        [1175, 0.09],
        [1568, 0.22],
    ],
    warn: [
        [660, 0.1],
        [660, 0.1],
    ],
    error: [[196, 0.32]],
};

export function feedback(kind) {
    try {
        navigator.vibrate?.(VIBRATION[kind] || VIBRATION.ok);
    } catch {
        // Some browsers refuse vibration without a recent tap: never mind.
    }
    if (!audio || audio.state !== "running") {
        return;
    }
    let at = audio.currentTime + 0.01;
    for (const [frequency, duration] of TONES[kind] || TONES.ok) {
        const oscillator = audio.createOscillator();
        const gain = audio.createGain();
        oscillator.type = "sine";
        oscillator.frequency.value = frequency;
        gain.gain.setValueAtTime(0.0001, at);
        gain.gain.exponentialRampToValueAtTime(0.2, at + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
        oscillator.connect(gain).connect(audio.destination);
        oscillator.start(at);
        oscillator.stop(at + duration + 0.02);
        at += duration + 0.035;
    }
}

/** Keep the screen on while scanning (released when the page hides; ask again then). */
export async function keepScreenOn() {
    try {
        return (await navigator.wakeLock?.request("screen")) || null;
    } catch {
        return null;
    }
}
