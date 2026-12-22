// How a strategy compares with buy and hold, read from the bootstrap of the Sharpe ratio.

/** 'better' | 'worse' | 'unclear' | null: the Sharpe ratio against buy and hold. */
export const verdictOf = (strategy) => {
  const c = strategy.comparison;
  if (!c) return null;
  const [low, high] = c.difference_interval;
  if (low > 0 && c.p_holm < 0.05) return 'better';
  if (high < 0) return 'worse';
  return 'unclear';
};

export const VERDICTS = {
  better: { label: 'Better', tone: 'positive' },
  worse: { label: 'Worse', tone: 'negative' },
  unclear: { label: 'Too close to call', tone: '' },
};
