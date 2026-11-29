import React, { useState } from 'react';
import AsideBacktest from '../../components/AsideComponent/AsideBacktest';
import KpiCards from '../../components/AnalyticsComponent/KpiCards';
import BacktestEquityChart from '../../components/BacktestComponents/BacktestEquityChart';
import BacktestTradesTable from '../../components/BacktestComponents/BacktestTradesTable';
import useBacktestApi from '@/hooks/useBacktestApi';
import './BacktestPage.scss';

const BacktestPage = () => {
  const [mode, setMode] = useState('single');
  const { runBacktest, run } = useBacktestApi();
  const [strategyTitles, setStrategyTitles] = useState([]);
  const rawResult = run.data;
  const loading = run.loading;

  // ⬇ гарантируем, что это массив
  const result = Array.isArray(rawResult) ? rawResult : rawResult ? [rawResult] : [];

  const handleBacktestRun = async (params, allStrategies = []) => {
    if (!params?.start_date || !params?.end_date) return;

    const safeStart = new Date(params.start_date);
    const safeEnd = new Date(params.end_date);

    if (isNaN(safeStart.getTime()) || isNaN(safeEnd.getTime())) return;

    const payload = {
      ticker: params.ticker,
      parameters: params.parameters || {},
      start_date: safeStart.toISOString(),
      end_date: safeEnd.toISOString(),
    };

    if (params.strategy_ids?.length === 2) {
      payload.strategy_ids = params.strategy_ids;

      const titles = params.strategy_ids.map((id) => {
        return allStrategies.find((s) => s.id === id)?.title ?? "Strategy";
      });

      setStrategyTitles(titles);
    } else if (params.strategy_id) {
      payload.strategy_ids = [params.strategy_id];
      const title = allStrategies.find((s) => s.id === params.strategy_id)?.title ?? "Strategy";
      setStrategyTitles([title]);
    }
    await runBacktest(payload);
  };

  const metrics = result.map((r) => r.metrics);
  const equityCurve = result.map((r) => r.equity_curve);
  const trades = mode === 'compare'
    ? result.map((r) => r.trades || [])
    : result[0]?.trades || [];

  return (
    <div className="backtest-grid">
      <AsideBacktest onRun={handleBacktestRun} mode={mode} setMode={setMode} />
      <KpiCards
        data={mode === 'compare' ? metrics : metrics[0]}
        mode={mode}
        loading={loading}
        titles={strategyTitles}
      />
      <BacktestEquityChart
        data={mode === 'compare' ? equityCurve : equityCurve[0]}
        mode={mode}
        loading={loading}
        titles={strategyTitles}
      />
      <BacktestTradesTable
        trades={trades}
        mode={mode}
        loading={loading}
        titles={strategyTitles}
      />
    </div>
  );
};

export default BacktestPage;