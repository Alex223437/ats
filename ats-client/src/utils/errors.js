/** Why the server refused a request, in its words, or the fallback. */
export const reasonOf = (error, fallback) => {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  // Fields that did not pass the check: [{ msg: 'Value error, Password must …' }]
  if (Array.isArray(detail) && detail.length) {
    return detail.map((item) => item.msg.replace(/^Value error, /, '')).join('\n');
  }
  return fallback;
};
