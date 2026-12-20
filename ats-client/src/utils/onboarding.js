// Steps of the dashboard's getting-started list that only the browser knows about.
export const BACKTEST_DONE_KEY = 'ats.gettingStarted.backtest';

export const markBacktestDone = () => {
  try {
    localStorage.setItem(BACKTEST_DONE_KEY, '1');
  } catch {
    /* storage unavailable: the step stays open */
  }
};
