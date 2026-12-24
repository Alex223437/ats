import { fromServer } from '@/i18n';

const capitalised = (text) => text.charAt(0).toUpperCase() + text.slice(1);

/** Why the server refused a request, in its words, or the fallback. */
export const reasonOf = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return fromServer(detail);
  // Fields that did not pass the check: [{ msg: 'Value error, Password must …' }]
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((item) => capitalised(fromServer(item.msg.replace(/^Value error, /, ''))))
      .join('\n');
  }
  return fallback;
};
