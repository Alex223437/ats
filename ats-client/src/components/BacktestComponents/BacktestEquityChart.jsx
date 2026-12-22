import Card from '@/components/ui/Card';
import GrowthChart from '@/components/ui/GrowthChart';
import { seriesOf } from './backtestText';

/** Growth of every strategy and of buy and hold from the same starting day. */
export default function BacktestEquityChart({ result }) {
  return (
    <Card
      title="Growth"
      hint="How the capital would have grown or shrunk since the first day, in percent. All lines start from the same money on the same day."
    >
      <GrowthChart data={result.curve} series={seriesOf(result)} />
    </Card>
  );
}
