/**
 * Local router: finds the guide or the quick query that answers a question, in
 * the browser and without any call. Pure functions, tested in tests_local.
 */

import { smallTalk } from "./small_talk";
import {
    COMMON_ACTIONS,
    contentWords,
    keyWords,
    likeness,
    normalize,
    singular,
    smallWords,
    stem,
} from "./text";

// «How many…»: the user wants a figure, not a lesson.
const COUNTING =
    /\b(cuant[oa]s?|total|totales|suma|importe|cifra|saldo|numero de|como van?|how (many|much)|number of|balance)\b/;
// «How many vendor bills are there»: records are counted, and an amount will not do.
const HOW_MANY =
    /^(?:(?:hola|buenas|oye|y|pues|pero|entonces|a ver|por favor|me|nos|puedes|podrias|decir(?:me|nos)?|dime|dinos|sabes|saber|quiero|quisiera|queria|necesito|gustaria|hello|hi|please|and|can|could|you|tell|i|want|need|to|know|do) )*(?:cuant[oa]s|(?:el |que )?numero de|(?:la |que )?cantidad de|how many|(?:the |what is the )?number of) /;
const MONEY =
    /\b(euros?|dolar(es)?|pesos|dinero|importes?|dollars?|pounds|money|amounts?)\b/;
// What is said around them and changes nothing.
const IN_ALL =
    /\b(en (total|(todo )?(el )?(sistema|odoo|programa)|la (empresa|compañia|base de datos))|(hay |existen |tenemos )?((ya )?(registrad|cread|guardad|metid)[oa]s|dad[oa]s de alta)|existen|hasta (hoy|ahora|la fecha)|a dia de hoy|in (total|all|(the )?(system|odoo|company|database))|registered|so far)\b/g;
// «…without a vendor», «…on Monday», «…and where»: not all of them, or something else.
const NOT_ALL =
    /\b(sin|no|ni|menos|salvo|excepto|otr[oa]s?|mas|donde|como|cuando|cual(es)?|quien(es)?|cuant[oa]s?|lunes|martes|miercoles|jueves|viernes|sabado|domingo|without|not|except|less|more|other|where|when|which|who|how|(mon|tues|wednes|thurs|fri|satur|sun)day)\b/;
// «How many of my…»: not the ones of the company.
const OWN = /\b(mis?|mi[oa]s?|my|mine)\b/;
// «How do I…»: the user wants to learn.
const LEARNING =
    /\b(como|enseña\w*|explica\w*|ayuda\w*|donde|pasos|manual|guia|tutorial|how (do|to|can)|where|show me|teach|guide)\b/;
// «Approve a bill», «I have to approve a bill»: something that is done. To see it is not.
const DOING =
    /^((quiero|queremos|necesito|debo|puedo|tengo que|hay que|i (want|need|have) to) )?(?!(ver|mirar|consultar|saber|listar|comparar|see|check|know)\b)(\S+[aei]r(me|se|lo|la|le|los|las|les)?|create|add|register|approve|make|enter|send|upload|import|export|print|pay|change|delete)\b/;
// «I have won an opportunity»: something has happened, and now what.
const DONE =
    /^(ya )?(se )?(me |nos )?(he|hemos|ha|han) \S+(ado|ido|cho|so|to) (un|una|unos|unas|el|la|los|las)\b/;
// «Which bills…», «who has…»: what there is, and not how it is done.
const WHICH =
    /^((y|oye|dime|lista|listado|relacion|list|tell me) (de |of )?)?(\S+s (\S+ |de \S+ )?que\b|que (?!(es|son|significa|hago|pongo|hay que|tengo que|puedo|debo|pasa|tal)\b)|cual(es)?\b|(a |de )?quien(es)?\b|(a|con|de) que\b|hay\b|tengo\b(?! que\b)|tenemos\b(?! que\b)|which\b|who\b)/;
// «What is a certification»: it is explained, and no guide nor figure does it.
const CONCEPT =
    /\b(que (es|son|significan?|quieren? decir)|para que (sirven?|es)|what (is|are|does|do) (?!there\b).*|meaning)\b/;
// «Delete all the bills»: no guide does it, however close it looks.
const DELETE_ALL =
    /\b(borr|elimin|quit|suprim|vaci|delete|remove|clear)\S* (\S+ )?(tod[oa]s?|all|every\w*)\b/;
// «How do I fill this in», «what is this screen for»: it is about what is open.
const THIS_SCREEN =
    /\b(est[ae] (pantalla|ventana|ficha|vista|pagina|formulario|documento)|esto|aqui|campos?|this (screen|window|page|view|form|record)|this|here|fields?)\b/;
const SCREEN_WORDS = new Set(
    keyWords(
        "pantalla ventana ficha vista pagina formulario documento campo campos rellenar llenar " +
            "completar poner pongo pone escribir hacer usar servir sirve sirven funcionar funciona " +
            "significar ver va van ayudas explicar entender obligatorio obligatorios screen window " +
            "page view form record field fields fill complete put write go goes use work mean " +
            "see tell explain understand required"
    )
);
const FILLING =
    /\b(re)?llen\S*|\b(complet|pon[eg]|escrib|campo|obligatori)\S*|\b(fill|put|write|complete|required|fields?)\b/;
// Its state or its days: «late», «still to be signed», «this month».
const STATE =
    /\b(pendientes?|(vencid|caducad|atrasad|retrasad|proxim)[oa]s?|en (curso|marcha)|(por|sin) \S+[aei]r|este (mes|año|trimestre)|esta semana|hoy|pending|overdue|late|this (week|month|quarter|year)|today)\b/;
// «Of a work», «to this vendor»: one of them, and a quick figure is about all of them.
const ABOUT_ONE =
    /\b(de|del|en|a|al|por|con|para|of|in|on|for|to|from) (una?|an?|(est|es)[ea]|this|that) (?!(mes|año|trimestre|semana|quincena|month|week|quarter|year)\b)/;
// A date in the question that a quick query may not take into account.
const PERIOD =
    /\b(ayer|hoy|semanas?|quincena|mes|meses|trimestre|años?|anterior|pasad[oa]s?|ultim[oa]s?|proxim[oa]s?|siguientes?|vienen?|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre|yesterday|today|weeks?|months?|quarter|years?|last|next|january|february|march|april|may|june|july|august|september|october|november|december|\d{1,4})\b/g;
// «Month by month» is not «this month».
const BY_MONTHS = /\b(por meses|mes a mes|cada mes|al mes|mensual(es)?|(by|per|each|every) month|monthly)\b/g;
// «The last month» is «the past month», and «the month that comes» is «the next month».
const SAME_PERIOD = [
    [/^(anterior|pasad|ultim)/, "last"],
    [/^(proxim|siguient|vien)/, "next"],
    [/^mes/, "month"],
];

const COMMON_WEIGHT = 0.45;
// A word that is in no guide: the question is about something else.
const UNKNOWN_WEIGHT = 1.8;
// «A task for Pedro», «an order of bricks»: in what is done there are names.
const NAME_WEIGHT = 0.9;
// What is left of a phrase with one word when its question word is not the same.
const OTHER_QUESTION = 0.62;
// What is left when the user asks for a fact («who has asked for holidays»).
const ASKS_A_FACT = 0.65;
const FACTS = /^(quien(es)?|cual(es)?|cuando|who|which|when)$/;
// «Where is the compressor»: a question of a guide about something unknown.
const SAME_QUESTION = 0.4;
// What a guide keeps when a figure is asked for, and a figure when it is a lesson.
const OTHER_KIND = {
    data: { guide: 0.6 },
    list: { guide: 0.85 },
    guide: { query: 0.6 },
};
// The same phrase, word by word: the other kind only comes after.
const OTHER_KIND_SAME_PHRASE = 0.92;
// «Courses expired» and «courses that expire» have the same roots.
const SAME_FORM = 0.05;
// «Invoiced this month» and «invoiced this year», when a figure is of both.
const OTHER_DAYS = 0.9;
// What is asked about somebody: «who has to sign» is not «what do I have to sign».
const ABOUT_WHO = 0.9;
// «My tasks» is not «the tasks».
const MINE = /\b(mi|mis|mio|mia|mios|mias|tengo|llevo|me|my|mine|i)\b/;
const NOT_MINE = 0.92;
// «How many clock-ins are there» is answered better by a count than by «who has clocked
// in», and not at all by «where are the bills».
const NOT_COUNTED = 0.9;
const PLACES = /^(donde|where)$/;
// Two words that are the same one, also with a mistake.
const SAME_WORD = 0.75;
// How sure it is of a count, and of a quick question that says the same: its card says
// more than a count.
const IS_COUNTED = 1;
const SAME_QUESTION_AS = 0.93;
// How much of the question a figure has to answer.
const ANSWERED = 0.8;
const NOT_ANSWERED = 0.5;
// Two answers so close that the user has to say which one.
const MARGIN = 0.06;
// An answer that is not so good, but far from the others, is good as well.
const FAR = 0.15;
const MAX_OPTIONS = 3;
const CLOSE = 0.35;
const MAX_CLOSE = 4;
const [CREATE, DELETE, FIND, SEE] = ["crear", "borrar", "buscar", "ver"].map(stem);
// «Find a bill», «where are the bills», «I want to see the bills»: what there is. Who
// asks for a button wants to know how to do something.
const LOOK_FOR =
    /^(?!.*\b(boton|button)\b)((por favor|please|quiero|queremos|necesito|puedo|como|no|me|i|want to|need to|how|where|do|can|cannot|t) )*(busc(o|ar?|amos)|encuentr[oa]|encontr(ar|amos)|ve[or]|mir(o|ar)|consult(o|ar)|donde (esta|estan|hay|veo|encuentro|busco)|find|search( for)?|look (for|at)|see|view|where (is|are)) ((todas|todos|all) )?((el|la|los|las|una?|unos|unas|mis?|the|an?|my) )?/;
// What is left then of a guide that teaches to do something with it, not to find it.
const NOT_LOOKING = 0.65;

function readPhrase(text) {
    const plain = normalize(text);
    return {
        text: plain,
        isHowMany: isHowMany(plain),
        words: keyWords(text),
        forms: new Set(contentWords(text).map(singular)),
        small: smallWords(text),
        period: periodIn(plain),
        isMine: MINE.test(plain),
        isLooking: LOOK_FOR.test(plain),
    };
}

/** The days that a text talks about: «hoy», «last month». */
function periodIn(text) {
    const words = (text.replace(BY_MONTHS, " ").match(PERIOD) || []).map((word) => {
        const same = SAME_PERIOD.find(([start]) => start.test(word));
        return same ? same[1] : word.replace(/s$/, "");
    });
    return [...new Set(words)].sort().join(" ");
}

/** An index of the items ({code, name, keywords}) ready to compare questions with. */
export function buildIndex(items) {
    const entries = items.map((item) => {
        const phrases = [item.name, ...(item.keywords || [])]
            .map(readPhrase)
            .filter((phrase) => phrase.text);
        const vocabulary = new Set(phrases.flatMap((phrase) => phrase.words));
        for (const word of keyWords(item.description || "")) {
            vocabulary.add(word);
        }
        const isToFind = vocabulary.has(FIND) || vocabulary.has(SEE);
        return { item, phrases, vocabulary: [...vocabulary], isToFind };
    });
    const frequency = new Map();
    for (const entry of entries) {
        for (const word of entry.vocabulary) {
            frequency.set(word, (frequency.get(word) || 0) + 1);
        }
    }
    return { entries, frequency, size: entries.length };
}

/**
 * An index of what can be counted: {code, name, words, personal}. Only the words matter:
 * what its records are called.
 *
 * head: what they are, and not of whom. «Milestones of the works» are milestones, and
 * «quotations and orders» are two things.
 */
export function buildCounts(items) {
    return items.map((item) => {
        const words = normalize(item.words);
        const head = / (y|e|and) /.test(words) ? "" : words.split(/ (?:de|del|of) /)[0];
        return { item, words: keyWords(words), head: keyWords(head) };
    });
}

/** The user asks how many there are, and not how much money. */
function isHowMany(plain) {
    return HOW_MANY.test(plain) && !MONEY.test(plain);
}

/** «How many bills are there in all» is «how many bills are there». */
function withoutInAll(text) {
    const plain = normalize(text);
    return isHowMany(plain) ? plain.replace(IN_ALL, " ").replace(/ +/g, " ").trim() : text;
}

/**
 * «How many vendor bills are there»: the records with that name are counted.
 *
 * @param {Object[]} counts result of buildCounts
 * @param {string} text what the user wrote
 * @returns {{item: Object|null, near: Object[]}} item: what is asked for and nothing
 *   else. near: the ones whose name has all the words («how many bills»)
 */
export function countOf(counts, text) {
    const plain = normalize(text);
    const asked = isHowMany(plain) ? withoutInAll(plain).replace(HOW_MANY, "") : "";
    const words = keyWords(asked);
    const has = (some, others) => some.every((word) => best(word, others) >= SAME_WORD);
    const near = words.length ? counts.filter((count) => has(words, count.words)) : [];
    const same = near.filter((count) => has(count.words, words));
    // «How many milestones»: there are no others than the ones of the works.
    const [only] = same.length || near.length > 1 ? same : near;
    const isAll = only && same.length < 2 && has(words, same.length ? words : only.head);
    const isMine = OWN.test(asked) || (only?.item.personal && MINE.test(asked));
    // «How many bills» is not about the approvals of the bills.
    const isThat = ({ head }) => !head.length || has(words, head);
    return {
        item: isAll && !isMine && !NOT_ALL.test(asked) ? only.item : null,
        near: preferred(near, isThat).map(({ item }) => item),
    };
}

function weightOf(index, word, unknown = UNKNOWN_WEIGHT) {
    if (COMMON_ACTIONS.has(word)) {
        return COMMON_WEIGHT;
    }
    const seen = index.frequency.get(word) || 0;
    // A rare word tells more than one that is in every guide.
    return seen ? 1 + Math.log(1 + index.size / seen) / 4 : unknown;
}

function best(word, words) {
    let result = 0;
    for (const other of words) {
        result = Math.max(result, likeness(word, other));
        if (result === 1) {
            break;
        }
    }
    return result;
}

/** Part of the weight of some words that is found in others, from 0 to 1. */
function coverage(index, words, others, unknown) {
    let found = 0;
    let total = 0;
    for (const word of words) {
        const weight = weightOf(index, word, unknown);
        total += weight;
        found += weight * best(word, others);
    }
    return total ? found / total : 0;
}

/** «Delete a contact» is not «add a contact», though they share the word that matters. */
function isOpposite(phrase, question) {
    const [has, asks] = [phrase.words, question.words];
    return (
        (asks.includes(DELETE) && has.includes(CREATE) && !has.includes(DELETE)) ||
        (asks.includes(CREATE) && has.includes(DELETE) && !has.includes(CREATE))
    );
}

/** «Where is a tool» has one word that matters: «where» is what tells it from others. */
function sameQuestion(phrase, question, isQuery) {
    if (isQuery) {
        // «Which works», «how many works», «list of works»: the figure is the same.
        const [asks, has] = [question, phrase].map(({ small }) => small.some(isWho));
        return asks && !has ? ABOUT_WHO : 1;
    }
    const facts = question.small.filter((word) => FACTS.test(word));
    const isOther =
        facts.some((word) => !phrase.small.includes(word)) || isOpposite(phrase, question);
    const kind = isOther ? ASKS_A_FACT : 1;
    if (phrase.words.length > 1 || !phrase.small.length) {
        return kind;
    }
    const shared = phrase.small.filter((word) => question.small.includes(word)).length;
    return kind * (OTHER_QUESTION + ((1 - OTHER_QUESTION) * shared) / phrase.small.length);
}

function isWho(word) {
    return /^(quien(es)?|who)$/.test(word);
}

/** How many of the words are written in the same way, from 0 to 1. */
function sameForms({ forms }, question) {
    const same = [...question.forms].filter((form) => forms.has(form)).length;
    return question.forms.size ? same / question.forms.size : 0;
}

/** «How many bills are there» is not «the bills to sign»: those are some of them. */
function countsAll(phrase, question, asked, said) {
    const isMore =
        said < ANSWERED ||
        (phrase.period && !question.period) ||
        (phrase.isMine && !question.isMine) ||
        phrase.small.some((word) => PLACES.test(word));
    if (asked >= SAME_WORD && isMore) {
        return NOT_ANSWERED;
    }
    return phrase.isHowMany ? 1 : NOT_COUNTED;
}

function scoreEntry(index, entry, question) {
    const isQuery = entry.item.kind === "query";
    const unknown = question.intent === "guide" && !isQuery ? NAME_WEIGHT : UNKNOWN_WEIGHT;
    let score = 0;
    for (const phrase of entry.phrases) {
        const asked = coverage(index, question.words, phrase.words, unknown);
        const said = coverage(index, phrase.words, question.words);
        const both = asked + said ? (2 * asked * said) / (asked + said) : 0;
        const same = sameQuestion(phrase, question, isQuery);
        const isUnknown =
            !isQuery && !asked && phrase.words.length === 1 && phrase.small.length > 1;
        const form = 1 - SAME_FORM * (1 - sameForms(phrase, question));
        const days = isQuery && phrase.period !== question.period ? OTHER_DAYS : 1;
        const whose = isQuery && phrase.isMine !== question.isMine ? NOT_MINE : 1;
        const count = isQuery && question.isHowMany ? countsAll(phrase, question, asked, said) : 1;
        const all = both * same * form * days * whose * count;
        score = Math.max(score, isUnknown && same === 1 ? SAME_QUESTION : all);
    }
    // The rest of the question can be in the other phrases of the same item.
    const rest = coverage(index, question.words, entry.vocabulary, unknown);
    const isOther = question.isLooking && !isQuery && !entry.isToFind;
    return (0.8 * score + 0.2 * rest) * (isOther ? NOT_LOOKING : 1);
}

/**
 * What kind of question it is: "data" (a figure), "guide" (how something is done),
 * "list" (what there is: «the bills to sign») or "".
 */
export function intentOf(question) {
    const text = normalize(question);
    if (COUNTING.test(text)) {
        return "data";
    }
    if (LEARNING.test(text) || DOING.test(text) || DONE.test(text)) {
        return "guide";
    }
    return WHICH.test(text) || STATE.test(text) ? "list" : "";
}

/**
 * The items sorted by how well they answer the question.
 *
 * @param {Object} index result of buildIndex
 * @param {string} text what the user wrote
 * @param {Object} [options]
 * @param {boolean} [options.partial] the user is still writing: the last word can
 *   be incomplete
 * @returns {{item: Object, score: number, isSame: boolean}[]} isSame: it has that phrase,
 *   word by word
 */
export function rank(index, text, { partial = false } = {}) {
    const question = { ...readPhrase(text), intent: intentOf(text) };
    if (!question.text) {
        return [];
    }
    const against = OTHER_KIND[question.intent] || {};
    const typing = partial && question.text.split(" ").pop();
    const result = [];
    for (const entry of index.entries) {
        const { kind } = entry.item;
        const isSame = entry.phrases.some((phrase) => phrase.text === question.text);
        let score = isSame ? 1 : scoreEntry(index, entry, question);
        if (against[kind]) {
            score *= isSame ? OTHER_KIND_SAME_PHRASE : against[kind];
        }
        if (kind === "query" && !partial && !isSame) {
            // Its figure answers the whole question or none of it: «how many bills
            // in November» is not the card of this month.
            const { period } = question;
            const isOther = period && !entry.phrases.some((phrase) => phrase.period === period);
            const covered = coverage(index, question.words, entry.vocabulary);
            // «How many bills are there» is not how much has been spent.
            const isAmount = question.isHowMany && entry.item.money;
            if (isOther || isAmount || covered < ANSWERED || ABOUT_ONE.test(question.text)) {
                score = Math.min(score, NOT_ANSWERED);
            }
        }
        if (typing && typing.length >= 2) {
            const starts = entry.phrases.some((phrase) =>
                phrase.text.split(" ").some((word) => word.startsWith(typing))
            );
            if (starts) {
                score += 0.25;
            }
        }
        if (score > 0) {
            result.push({ item: entry.item, score: Math.min(1, score), isSame });
        }
    }
    return result.sort(
        (a, b) => b.score - a.score || (a.item.sequence || 0) - (b.item.sequence || 0)
    );
}

/** All its words are known, or the others are the names of what the user does. */
function isUnderstood(index, text) {
    const isKnown = (word) => index.frequency.has(word) || COMMON_ACTIONS.has(word);
    return intentOf(text) === "guide" || keyWords(text).every(isKnown);
}

function itemsOf(entries, limit = entries.length) {
    return entries.slice(0, limit).map(({ item }) => item);
}

/**
 * The decision of the router: the item to offer straight away, the ones among which the
 * user has to choose, or the closest ones when it is not sure.
 *
 * @returns {{match: Object|null, options: Object[], close: Object[], score: number,
 *   isSame: boolean}} isSame: one of them has that phrase, word by word
 */
export function route(index, text, threshold) {
    const ranked = rank(index, text);
    const same = ranked.filter(({ isSame }) => isSame);
    // Nothing is closer than the same phrase.
    const pool = same.length ? same : ranked;
    const score = pool[0]?.score || 0;
    const lead = score - (pool[1]?.score || 0);
    // A figure that is not the one that was asked for is worse than none.
    const isFigure = pool[0]?.item.kind === "query";
    const plain = normalize(text);
    const isFar =
        !isFigure &&
        !isHowMany(plain) &&
        score >= threshold - FAR &&
        lead >= FAR &&
        isUnderstood(index, text);
    const isEnough = score >= threshold || isFar;
    const isClear = isEnough && (same.length || !(CONCEPT.test(plain) || DELETE_ALL.test(plain)));
    const first = isClear ? pool.filter((entry) => score - entry.score < MARGIN) : [];
    return {
        match: first.length === 1 ? first[0].item : null,
        options: first.length > 1 ? itemsOf(first, MAX_OPTIONS) : [],
        close: itemsOf(
            ranked.filter((entry) => entry.score >= CLOSE),
            MAX_CLOSE
        ),
        score,
        isSame: Boolean(same.length),
    };
}

/** It asks about the screen that is open, and about nothing in particular. */
function isAboutScreen(text) {
    const plain = normalize(text);
    const isFact = COUNTING.test(plain) || /\b(quien(es)?|cuando|who|when)\b/.test(plain);
    const words = keyWords(text);
    return THIS_SCREEN.test(plain) && !isFact && words.every((word) => SCREEN_WORDS.has(word));
}

// «Go to…», «open…», «take me to…»: the user names a place. «Open a request» and «I am
// going to register…» do not.
const GO_TO =
    /^((por favor|please|quiero|necesito|puedes|me) )*((ir|ve|vete|voy|vamos|llevame|llevarme|abre|abreme|abrir|entra|entrar) (?!una? |a \S+[aei]r\b)|(go to|open|take me to|bring me to) (?!an? ))/;
// How much of what follows is the name of a menu.
const IS_GOING = 0.7;
// What is looked for is the name of a menu, and better than the best guide by that much.
const IS_THERE = 0.9;
const THERE_LEAD = 0.15;
// Two menus with the same name: «Products» of the sales and of the warehouse. «Billing»
// and «bill» are not the same.
const SAME_NAME = 0.03;

/** The ones that pass, or all of them when none does. */
function preferred(list, passes) {
    const found = list.filter(passes);
    return found.length ? found : list;
}

/**
 * Of the menus with a name, the one of the app that is open and the app with it. The
 * report of the products is not what is meant by «the products».
 */
function closest(places, app) {
    const own = preferred(places, (place) => place.app === app || !place.path);
    return preferred(own, (place) => !place.isAside).slice(0, MAX_CLOSE);
}

/**
 * What the assistant does with a question before it asks the server.
 *
 * @param {string} text
 * @param {Object} indexes results of buildIndex
 * @param {Object} indexes.items the guides and the quick questions
 * @param {Object} indexes.places the menus
 * @param {Object[]} [indexes.counts] result of buildCounts
 * @param {number} threshold how sure it has to be of an item
 * @param {string} [app] XML ID of the menu of the app that is open
 * @returns {{kind: string, talk: string, items: Object[], close: Object[],
 *   places: Object[], isGoing: boolean, isFilling: boolean}}
 *   kind: "talk" (a greeting), "screen" (what is open), "guide", "query" or "place" (the
 *   answer is in items), "choose" (it is one of the items) or "ask" (it does not know).
 *   «close» and «places» are what looks like the question. isGoing: the user has asked to
 *   go to the place. isFilling: what has to be put in the screen that is open.
 */
export function decide(text, { items, places, counts = [] }, threshold, app = "") {
    const talk = smallTalk(text);
    if (talk) {
        return { kind: "talk", talk, items: [], close: [], places: [] };
    }
    const plain = normalize(text);
    if (isAboutScreen(text)) {
        const isFilling = FILLING.test(plain);
        return { kind: "screen", isFilling, talk: "", items: [], close: [], places: [] };
    }
    const asked = withoutInAll(text);
    const { match, options, close, score, isSame } = route(items, asked, threshold);
    const counted = countOf(counts, text);
    const isKnown = match?.kind === "query" && score >= SAME_QUESTION_AS;
    if (counted.item && !isKnown && IS_COUNTED >= threshold) {
        return { kind: "query", talk: "", items: [counted.item], close, places: [] };
    }
    const isGoing = GO_TO.test(plain);
    const isLooking = !isGoing && LOOK_FOR.test(plain);
    const name = plain.replace(isGoing ? GO_TO : LOOK_FOR, "");
    const near = rank(places, name).filter((entry) => entry.score >= CLOSE);
    const best = near[0]?.score || 0;
    const chosen = match ? [match] : options;
    const answer = {
        talk: "",
        close: [...counted.near, ...close].filter((item) => !chosen.includes(item)),
        places: itemsOf(near, MAX_CLOSE),
    };
    // Without one of those verbs, only its exact name, and if nothing else is asked.
    const isName = best === 1 && (score < 1 || (near[0].isSame && !isSame));
    const isNamed = isName && !isLooking && !intentOf(text);
    // The bills, the contacts… are in their menu, unless a guide teaches to find them.
    const isThere = isLooking && best >= IS_THERE && best - score > THERE_LEAD;
    if (isGoing ? best >= IS_GOING : isNamed || isThere) {
        const same = near.filter((entry) => best - entry.score < SAME_NAME);
        const found = closest(itemsOf(same), app);
        return { ...answer, kind: "place", items: found, isGoing };
    }
    if (chosen.length) {
        return { ...answer, kind: match ? match.kind : "choose", items: chosen };
    }
    return { ...answer, kind: "ask", items: [] };
}
