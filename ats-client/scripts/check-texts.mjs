// Finds texts of the interface without a Czech translation, translations that nobody uses,
// and texts in the pages that skip t(). Run by `npm run check:texts` and in CI.

import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parse } from '@babel/parser';

const SRC = new URL('../src/', import.meta.url).pathname;
const read = (name) => JSON.parse(readFileSync(join(SRC, 'i18n', name), 'utf8'));
const czech = read('cs.json');
const server = read('cs.server.json');

// Attributes whose text a person reads or hears.
const SPOKEN = new Set(
  'title label hint help placeholder aria-label alt description subtitle message confirmText cancelText busyText'.split(
    ' '
  )
);
// The same in both languages.
const NAMES = new Set(
  'RSI,EMA 10,Alpaca,Alpaca: …,PK…,AK…,USD,Sharpe,Bollinger Bands,Bollinger %B'.split(',')
);
// Words with a capital letter that nobody reads: keys, columns of the data, modes of a strategy.
const CODE = new Set('Escape,Date,Close,FullAuto,NotifyOnly,Unexpected error'.split(','));
const FORMS = ['one', 'few', 'many', 'other'];

const problems = [];
const used = new Set();

const holes = (text) => (String(text).match(/\{\w+\}/g) || []).sort().join(' ');
const words = (text) => /\p{L}{2}/u.test(text) && !NAMES.has(text.trim());
/** A sentence, or a single word that begins like one. */
const written = (text) =>
  (/^\s*\p{Lu}\p{Ll}/u.test(text) || /^[\p{L}\s,]+ [\p{L}\s,]+[.?!:]$/u.test(text)) &&
  !NAMES.has(text) &&
  !CODE.has(text);
const constant = (node) => {
  if (node?.type === 'StringLiteral') return node.value;
  if (node?.type === 'TemplateLiteral' && !node.expressions.length) {
    return node.quasis[0].value.cooked;
  }
  return null;
};

const use = (node, where) => {
  const text = constant(node);
  if (text === null) problems.push(`${where} the text of t() has to be written out`);
  else used.add(text);
  return text;
};

const check = (node, where) => {
  if (node.type === 'StringLiteral' && written(node.value)) {
    problems.push(`${where} text without t(): ${node.value}`);
  }
  if (node.type === 'TemplateLiteral') {
    const text = node.quasis.map((part) => part.value.cooked).join('…');
    if (written(text)) problems.push(`${where} text without t(): ${text}`);
  }
  if (node.type === 'CallExpression' && node.callee.name === 't') {
    const text = use(node.arguments[0], where);
    if (text !== null && typeof czech[text] !== 'string') {
      problems.push(`${where} no translation: ${text}`);
    }
  }
  if (node.type === 'CallExpression' && node.callee.name === 'plural') {
    const text = use(node.arguments[2], where);
    if (text !== null && FORMS.some((form) => !czech[text]?.[form])) {
      problems.push(`${where} needs the forms ${FORMS.join(', ')}: ${text}`);
    }
  }
  if (node.type === 'JSXOpeningElement' && node.name.name === 'T') {
    const attribute = node.attributes.find((a) => a.name?.name === 'text');
    const text = use(attribute.value.expression ?? attribute.value, where);
    if (text !== null && !czech[text]) problems.push(`${where} no translation: ${text}`);
    return;
  }
  if (node.type === 'JSXText' && words(node.value)) {
    problems.push(`${where} text without t(): ${node.value.trim()}`);
  }
  if (node.type === 'JSXAttribute' && SPOKEN.has(node.name.name)) {
    const text = constant(node.value?.expression ?? node.value);
    if (text !== null && words(text)) problems.push(`${where} text without t(): ${text}`);
  }
};

const walk = (node, file) => {
  if (!node || typeof node.type !== 'string' || node.type === 'ImportDeclaration') return;
  check(node, `${file}:${node.loc.start.line}`);
  // Its texts are looked at with the call.
  if (node.type === 'CallExpression' && ['t', 'plural'].includes(node.callee.name)) {
    node.arguments.filter((a) => constant(a) === null).forEach((a) => walk(a, file));
    return;
  }
  // The text of <T> is looked at with its element.
  if (node.type === 'JSXOpeningElement' && node.name.name === 'T') {
    node.attributes.filter((a) => a.name?.name !== 'text').forEach((a) => walk(a, file));
    return;
  }
  for (const [key, child] of Object.entries(node)) {
    if (key === 'loc' || key.endsWith('Comments')) continue;
    if (Array.isArray(child)) child.forEach((item) => walk(item, file));
    else if (child && typeof child === 'object') walk(child, file);
  }
};

for (const name of readdirSync(SRC, { recursive: true })) {
  if (!/\.jsx?$/.test(name) || name.startsWith('i18n')) continue;
  const code = readFileSync(join(SRC, name), 'utf8');
  walk(parse(code, { sourceType: 'module', plugins: ['jsx'] }).program, join('src', name));
}

for (const [text, translation] of Object.entries(czech)) {
  if (!used.has(text)) problems.push(`cs.json: nobody uses: ${text}`);
  for (const form of typeof translation === 'string' ? [translation] : Object.values(translation)) {
    if (holes(form) !== holes(text)) problems.push(`cs.json: other {…} than in: ${text}`);
  }
}
for (const [text, translation] of Object.entries(server)) {
  const known = holes(text).split(' ');
  if (
    holes(translation)
      .split(' ')
      .some((hole) => !known.includes(hole) && hole)
  ) {
    problems.push(`cs.server.json: other {…} than in: ${text}`);
  }
}

const found = [...new Set(problems)];
if (found.length) {
  console.error(found.join('\n'));
  console.error(`\n${found.length} problems`);
  process.exitCode = 1;
} else {
  console.log(`${used.size} texts, all of them in Czech`);
}
