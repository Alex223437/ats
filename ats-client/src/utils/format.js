// One format for every number and date in the interface, by the rules of its language:
// $41,250.18, 2.74% and 18 Dec 2026, or „41 250,18 $“, „2,74 %“ and „18. 12. 2026“.

import { fromServer, language, locale } from '@/i18n';

const czech = language === 'cs';

const dollars = (digits) =>
  new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: 'USD',
    currencyDisplay: 'narrowSymbol',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
const cents = dollars(2);
const whole = dollars(0);

/** A true minus sign: as wide as the plus and at the same height. */
const withMinus = (text) => text.replace('-', '−');

const toNumber = (value) => {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
};

export const isNumber = (value) => toNumber(value) !== null;

/** $41,250.18 (negative: −$218.00) */
export const money = (value) => {
  const number = toNumber(value);
  return number === null ? '—' : withMinus(cents.format(number));
};

/** $41,250 on an axis; cents only between two whole dollars */
export const wholeMoney = (value) => {
  const number = toNumber(value);
  if (number === null) return '—';
  const rounded = Number(number.toFixed(2));
  return withMinus((Number.isInteger(rounded) ? whole : cents).format(rounded));
};

/** +$412.37 / −$218.00 */
export const signedMoney = (value) => {
  const number = toNumber(value);
  if (number === null) return '—';
  return number > 0 ? `+${money(number)}` : money(number);
};

/** 1,234.56 */
export const number = (value, digits = 2) => {
  const n = toNumber(value);
  if (n === null) return '—';
  return withMinus(
    n.toLocaleString(locale, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })
  );
};

/** A number as somebody wrote it, with no zeros added: 0.05 / 30 */
export const plainNumber = (value) => {
  const n = toNumber(value);
  return n === null ? '—' : withMinus(n.toLocaleString(locale, { maximumFractionDigits: 6 }));
};

/** Shares, a fraction of one included: 3 / 0.5714 */
export const shares = (value) => {
  const n = toNumber(value);
  if (n === null) return '—';
  const digits = Math.abs(n) < 0.01 ? 6 : 4;
  return withMinus(n.toLocaleString(locale, { maximumFractionDigits: digits }));
};

/** Czech puts a space before the sign, one that does not break the line. */
const withPercent = (text) => (czech ? `${text}\u00a0%` : `${text}%`);

export const plainPercent = (value) => withPercent(plainNumber(value));

/** A value already in percent: 2.74 -> 2.74% (signed: +2.74%) */
export const percent = (value, { digits = 2, signed = false } = {}) => {
  const n = toNumber(value);
  if (n === null) return '—';
  // What rounds to zero is zero: neither +0.00% nor −0.00%.
  const rounded = Number(n.toFixed(digits)) || 0;
  const text = withPercent(number(rounded, digits));
  return signed && rounded > 0 ? `+${text}` : text;
};

/** A ratio: 0.0274 -> +2.74% */
export const ratioPercent = (value, options) => {
  const n = toNumber(value);
  return n === null ? '—' : percent(n * 100, options);
};

/** Tone of a signed value for styling: 'positive' | 'negative' | '' */
export const tone = (value) => {
  const n = toNumber(value);
  if (n === null || n === 0) return '';
  return n > 0 ? 'positive' : 'negative';
};

const currentYear = new Date().getFullYear();

/** The server stores times in UTC without saying so; the browser would read them as local. */
const toDate = (value) =>
  new Date(typeof value === 'string' && /T[\d:.]+$/.test(value) ? `${value}Z` : value);

/** Czech writes months as numbers, English as words: a number would be read as a day. */
const DATES = czech ? 'cs-CZ' : 'en-GB';
const MONTH = czech ? 'numeric' : 'short';

const inWords = (value, options, missing) => {
  const date = value ? toDate(value) : null;
  if (!date || Number.isNaN(date.getTime())) return missing;
  return date.toLocaleString(DATES, options(date));
};

const day = { day: 'numeric', month: MONTH };

/** 18 Dec, 22:04 (with the year when it is not this year) */
export const dateTime = (value) =>
  inWords(
    value,
    (date) => ({
      ...day,
      ...(date.getFullYear() !== currentYear && { year: 'numeric' }),
      hour: '2-digit',
      minute: '2-digit',
    }),
    '—'
  );

/** 18 Dec 2026 */
export const date = (value) => inWords(value, () => ({ ...day, year: 'numeric' }), '—');

/** 18 Dec (chart axes) */
export const shortDate = (value) => inWords(value, () => day, '');

/** Dec 26 / „12/2026“ (axes over years) */
export const monthYear = (value) =>
  inWords(value, () => ({ month: MONTH, year: czech ? 'numeric' : '2-digit' }), '');

/** partially_filled -> Partially filled */
export const label = (value) => {
  if (!value) return '—';
  const text = String(value).replace(/_/g, ' ').toLowerCase();
  return fromServer(text.charAt(0).toUpperCase() + text.slice(1));
};
