// One format for every number and date in the interface.

const usd = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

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
  return number === null ? '—' : withMinus(usd.format(number));
};

/** $41,250 on an axis; cents only between two whole dollars */
export const wholeMoney = (value) => {
  const text = money(value);
  return text.endsWith('.00') ? text.slice(0, -3) : text;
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
    n.toLocaleString('en-US', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })
  );
};

/** Shares, a fraction of one included: 3 / 0.5714 */
export const shares = (value) => {
  const n = toNumber(value);
  if (n === null) return '—';
  const digits = Math.abs(n) < 0.01 ? 6 : 4;
  return withMinus(n.toLocaleString('en-US', { maximumFractionDigits: digits }));
};

/** A value already in percent: 2.74 -> 2.74% (signed: +2.74%) */
export const percent = (value, { digits = 2, signed = false } = {}) => {
  const n = toNumber(value);
  if (n === null) return '—';
  // What rounds to zero is zero: neither +0.00% nor −0.00%.
  const rounded = Number(n.toFixed(digits)) || 0;
  const text = withMinus(`${rounded.toFixed(digits)}%`);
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

/** 18 Dec, 22:04 (with the year when it is not this year) */
export const dateTime = (value) => {
  if (!value) return '—';
  const date = toDate(value);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    ...(date.getFullYear() !== currentYear && { year: 'numeric' }),
    hour: '2-digit',
    minute: '2-digit',
  });
};

/** 18 Dec 2026 */
export const date = (value) => {
  if (!value) return '—';
  const d = toDate(value);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
};

/** 18 Dec (chart axes) */
export const shortDate = (value) => {
  if (!value) return '';
  const d = toDate(value);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
};

/** partially_filled -> Partially filled */
export const label = (value) => {
  if (!value) return '—';
  const text = String(value).replace(/_/g, ' ').toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
};
