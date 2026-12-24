import { Fragment } from 'react';
import { t } from './index';

/** A text with elements in it: <T text="No account yet? {link}" link={<Link … />} /> */
const T = ({ text, ...values }) =>
  t(text)
    .split(/\{(\w+)\}/)
    .map((part, i) => <Fragment key={i}>{i % 2 ? values[part] : part}</Fragment>);

export default T;
