import useApiRequest from './useApiRequest';

/** Backtest of up to four strategies on one ticker against buy-and-hold. */
const useBacktestApi = () => {
  const run = useApiRequest(false);
  const runBacktest = (data) => run.request({ method: 'POST', url: '/backtest/run', data });
  return { run, runBacktest };
};

export default useBacktestApi;
