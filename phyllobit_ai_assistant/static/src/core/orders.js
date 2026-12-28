/**
 * «Make me an invoice» is an order: the user wants it done, and not a lesson of how it is
 * done. «How do I make an invoice» and «make an invoice» are the names of a guide. Pure
 * functions, without Odoo: they are tested in tests_local.
 */

import { normalize } from "./text";

// What is said before what matters.
const POLITE = new RegExp(
    "^(?:(?:hola|holi|buenas( (tardes|noches))?|buenos dias|buen dia|oye|mira|a ver|venga|phyllobit|por ?favor|" +
        "porfa|porfis|vale|perfecto|genial|gracias|bueno|pues|entonces|luego|despues|tambien|ahora|y|" +
        "hello|hi|hey|please|ok|okay|great|perfect|thanks|now|then|also|and|so) )+"
);
const PLEASE = /\bplease\b/;

// The verbs of what the assistant can do in a form, as they are said to somebody.
const ORDERS = [
    "cre[ae]|haz|haga|prepar[ae]|gener[ae]|registr[ae]|apunta|anot[ae]|rellen[ae]|llen[ae]|complet[ae]",
    "agreg(?:a|ue)|añad[ae]|met[ae]|pon|ponga|escrib[ae]|redact[ae]|introduc[ei]|introduzca|emit[ae]",
    "solicit[ae]|convo(?:ca|que)|cambi[ae]|modifi(?:ca|que)|actuali(?:za|ce)|corri(?:ge|ja)",
].join("|");
// These are also the names of things: «agenda», «factura», «programa».
const NAMES = "program[ae]|agend[ae]|reserv[ae]|factur[ae]|carg[ae]|pid[ae]|mont[ae]|apunte";
const PRONOUNS = "(?:me|nos|le|les)?(?:lo|la|los|las)?";
const PRONOUN = "(?:me|nos|le|les|lo|la|los|las)(?:lo|la|los|las)?";
const SOMETHING = "(?:una?|el|la|los|las|otr[oa]|est[ea]|esto|\\d+|dos|tres)";
// «Que me hagas…»
const WISHES =
    "cre(?:es|en?)|hag(?:as|an?)|(?:prepar|gener|registr|apunt|anot|rellen|llen|complet|redact|solicit|program|" +
    "agend|cambi|factur|reserv|mont)(?:es|en?)|(?:añad|met|escrib|emit)(?:as|an?)|pong(?:as|an?)|" +
    "introduzcas?|(?:agreg|convoq|modifiq)ues?|actualices?|corrijas?|des de alta";
// «Me haces…»
const ASKED =
    "haces|pones|introduces|corriges|das de alta|(?:añad|met|escrib|emit)es|(?:cre|prepar|gener|registr|apunt|" +
    "anot|rellen|llen|complet|redact|solicit|program|agend|cambi|factur|reserv|mont|agreg|convoc|modific|actualiz)as";
// «Puedes hacer…»
const PLAIN =
    "(?:hac|met|pon)er|(?:añad|escrib|introduc|emit|correg)ir|dar de alta|(?:cre|prepar|gener|registr|apunt|" +
    "anot|rellen|llen|complet|redact|solicit|program|agend|cambi|factur|reserv|mont|agreg|convoc|modific|actualiz)ar";
const ENGLISH =
    "create|make|prepare|draft|write|generate|register|add|fill(?: (?:in|out))?|complete|schedule|book|enter|" +
    "record|set up|log|issue|change|update|correct";

const IS_ORDER = [
    // «Prepare the roster» is English, and the name of a guide.
    `(?:${ORDERS})${PRONOUNS}(?! the )`,
    `(?:${NAMES})${PRONOUN}`,
    `(?:${NAMES}) ${SOMETHING}`,
    "da(?:me|le|nos)?(?:lo|la)? de alta",
    // «Remind me how it is done» is a doubt.
    "(?:recuerd[ae]|avis[ae])(?:me|nos)(?:lo|la)?(?! (?:como|cual|cuales|cuant\\S*|donde|quien|quienes) )",
    "(?:me |nos )(?:recuerdas|avisas)(?! (?:como|cual|cuales|cuant\\S*|donde|quien|quienes) )",
    "remind (?:me|us)(?! (?:how|what|which|who|where) )",
    `(?:me |nos )(?:lo |la |los |las )?(?:${ASKED})`,
    `(?:me |nos )?(?:puedes|podrias|puede|podria|quieres|te importa|te importaria)(?: por favor)? (?:${PLAIN})${PRONOUNS}`,
    `(?:quiero|queria|quisiera|queremos|necesito|necesitamos|me gustaria|hace falta) que (?:me |nos |le )?(?:lo |la |los |las )?(?:${WISHES})`,
    `(?:${ENGLISH}) (?:me|us)`,
    `(?:can|could|would|will) you (?:please )?(?:${ENGLISH})`,
    `i (?:want|need|would like|d like) you to (?:${ENGLISH})`,
    "(?:prepare|draft|generate) (?:an?|this)",
    "do (?:it|this) for me",
].map((words) => new RegExp(`^(?:${words})(?= |$)`));

/** «Crear», «quiero crear», «create»: on their own, they are how something is done. */
const TO_DO = new RegExp(
    `^(?:(?:quiero|queria|quisiera|necesito|vamos a|voy a|ayudame a|hay que|tengo que|i (?:want|need|have) to|help me) )?(?:(?:${PLAIN})${PRONOUNS}|${ENGLISH})(?= |$)`
);
// «…of 500 €», «…of 20 bags», «…called "Order the crane"»: nobody asks for a lesson of that.
const DETAILS = [
    /\d[\d.,]*\s?(?:[€$£]|(?:euros?|eur|usd|dolares|dólares|pesos|dollars|pounds)\b)/i,
    /[€$£]\s?\d/,
    /\b\d+\s?(?:%|unidades|unidad|uds?\b|horas?\b|sacos?|cajas?|metros?|m[23²³]|kg|units?|hours?|bags?|boxes)/i,
    /["«“][^"»”]{3,}["»”]/,
];

const TO_SAVE = new RegExp(
    "^(?:(?:si|vale|ok|okay|perfecto|genial|correcto|listo|todo bien|esta bien|de acuerdo|ya|yes|right|great|perfect|please|por ?favor|pues) )*" +
        "(?:guarda(?:r)?(?:me|mela|melo)?(?:lo|la|los|las)?|guardalo ya|puedes guardar(?:lo|la)?|save(?: it| this)?)" +
        "(?: (?:ya|ahora|por ?favor|gracias|now|please|thanks))*$"
);

/** «Save it», about what has just been written in a form. */
export function isToSave(text) {
    return TO_SAVE.test(normalize(text));
}

/**
 * The user asks the assistant to do something for them.
 *
 * @param {string} text what they have written
 */
export function isOrder(text) {
    const said = normalize(text);
    const plain = said.replace(POLITE, "");
    if (IS_ORDER.some((words) => words.test(plain))) {
        return true;
    }
    const isAsked = PLEASE.test(said) && !/\bhow\b/.test(said);
    return TO_DO.test(plain) && (isAsked || DETAILS.some((detail) => detail.test(text)));
}
