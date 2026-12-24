// The interface in Czech and English. The English text in the code is the key: its Czech
// comes from cs.json, that of a text written by the server from cs.server.json. A text
// without a translation is shown in English; `npm run check:texts` finds it before that.

import czech from './cs.json';
import czechServer from './cs.server.json';

const KEY = 'ats.language';

export const LANGUAGES = [
  { value: 'cs', label: 'Čeština' },
  { value: 'en', label: 'English' },
];

const chosen = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
};

/** The first language of the browser that we have; a Slovak reads Czech. */
const ofBrowser = () => {
  const codes = (navigator.languages || []).map((code) => code.slice(0, 2).toLowerCase());
  const known = codes.find((code) => ['cs', 'sk', 'en'].includes(code));
  return known === 'cs' || known === 'sk' ? 'cs' : 'en';
};

const saved = chosen();
export const language = LANGUAGES.some(({ value }) => value === saved) ? saved : ofBrowser();
export const locale = language === 'cs' ? 'cs-CZ' : 'en-US';

/** The language stays the same as long as the page is open, so a new one opens it again. */
export const setLanguage = (value) => {
  try {
    localStorage.setItem(KEY, value);
  } catch {
    /* storage unavailable: the language of the browser stays */
  }
  window.location.reload();
};

const fill = (text, values) =>
  text.replace(/\{(\w+)\}/g, (all, name) => (name in values ? values[name] : all));

/** In Czech a line does not end with a one-letter word and does not begin with %. */
const typeset = (text) =>
  text.replace(/(?<![\p{L}\p{N}])([ksvzouai]) /giu, '$1\u00a0').replace(/ (?=[%$])/g, '\u00a0');

const lookUp = (text) => (language === 'cs' ? czech[text] : undefined);
const czechOnly = (text) => (language === 'cs' ? typeset(text) : text);

/** 'Buy|verb' is „Koupit“ and 'Buy' „Nákup“, in English both are "Buy". */
const withoutContext = (text) => text.split('|')[0];

/** t('Orders ({count})', { count: 3 }) */
export const t = (text, values = {}) =>
  fill(czechOnly(lookUp(text) ?? withoutContext(text)), values);

const pluralOf = new Intl.PluralRules(locale);
const count = new Intl.NumberFormat(locale, { maximumFractionDigits: 6 });

/** plural(3, '{n} trade', '{n} trades'); Czech has its forms under the second text. */
export const plural = (n, one, other, values = {}) => {
  const forms = lookUp(other) ?? { one, other };
  const text = forms[pluralOf.select(n)] ?? forms.other;
  return fill(czechOnly(text), { n: count.format(n), ...values });
};

const list = new Intl.ListFormat(locale, { type: 'conjunction' });

/** A, B and C */
export const listOf = (names) => list.format(names);

// --- texts of the server -----------------------------------------------------------------

const lowerFirst = (text) => text.charAt(0).toLowerCase() + text.slice(1);

/** 'No prices of {ticker}' matches the same sentence with any ticker in it. */
const patternOf = (text) =>
  new RegExp(
    `^${text
      .split(/(\{\w+\})/)
      .map((part) =>
        /^\{\w+\}$/.test(part)
          ? `(?<${part.slice(1, -1)}>.+)`
          : part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
      )
      .join('')}$`,
    'i'
  );

const messages = Object.entries(czechServer);
const exact = new Map(messages.map(([text, translation]) => [text.toLowerCase(), translation]));
const patterns = messages
  .filter(([text]) => text.includes('{'))
  .map(([text, translation]) => [patternOf(text), translation]);

/** The server writes 1000.00, 2026-12-24 and 5Min into its sentences. */
const localValue = (value) => {
  if (/^\d+Min$/.test(value)) return value.replace('Min', '\u00a0min');
  if (/^\d{4}-\d\d-\d\d$/.test(value)) {
    return new Date(value).toLocaleDateString(locale, { timeZone: 'UTC' });
  }
  if (!/^\d+(\.\d+)?$/.test(value)) return value;
  const digits = value.split('.')[1]?.length ?? 0;
  return Number(value).toLocaleString(locale, { minimumFractionDigits: digits });
};

const translateSentence = (text) => {
  let result = exact.get(text.toLowerCase());
  if (!result) {
    const [pattern, translation] = patterns.find(([p]) => p.test(text)) ?? [];
    if (!pattern) return null;
    const values = Object.entries(text.match(pattern).groups);
    result = fill(
      translation,
      Object.fromEntries(values.map(([name, value]) => [name, localValue(value)]))
    );
  }
  const first = text.charAt(0);
  return typeset(first === first.toUpperCase() ? result : lowerFirst(result));
};

const translateMessage = (text) =>
  translateSentence(text) ??
  text
    .split(/(?<=[.!?])\s+/)
    .map((sentence) => translateSentence(sentence) ?? sentence)
    .join(' ');

/**
 * A message or a value written by the server, for example why a strategy could not trade:
 * "AAPL: the price service did not answer. SPY: …". Alpaca's own words stay in English.
 */
export const fromServer = (text) => {
  if (language === 'en' || !text) return text;
  return String(text)
    .split(/\s+(?=[A-Z][A-Z0-9.]*: )/)
    .map((part) => {
      const [, ticker, message] = part.match(/^([A-Z][A-Z0-9.]*: )(.+)$/s) ?? [null, '', part];
      return ticker + translateMessage(message);
    })
    .join(' ');
};
