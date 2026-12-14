import {
  CartesianGrid, Line, LineChart, ReferenceDot, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

export type AccuracySample = {turn: number; matched: number; total: number};

type Props = {
  training: AccuracySample[];
  intact?: AccuracySample;
  scrambled?: AccuracySample;
  relearning: AccuracySample[];
  before?: AccuracySample;
  after?: AccuracySample;
};

const sections = ["Training", "Scramble", "Relearn", "Fresh test"];
const green = "#476321", rust = "#a5482c";
const accuracy = (sample: AccuracySample) => 100 * sample.matched / sample.total;
const displayPercent = (sample?: AccuracySample) => sample ? `${Math.round(accuracy(sample))}%` : "—";

function comparisonText(before?: AccuracySample, after?: AccuracySample) {
  if (!before || !after) return before ? `${displayPercent(before)} → —` : "—";
  return `${displayPercent(before)} → ${displayPercent(after)}`;
}

function changeText(before?: AccuracySample, after?: AccuracySample) {
  if (!before || !after) return "Waiting for both runs";
  const delta = Math.round(accuracy(after)) - Math.round(accuracy(before));
  return delta === 0 ? "No change at this precision" : `${delta > 0 ? "+" : "−"}${Math.abs(delta)} percentage points`;
}

export function AccuracyChart({training, intact, scrambled, relearning, before, after}: Props) {
  const trainingLatest = training.at(-1);
  const relearningLatest = relearning.at(-1);
  function practicePoints(series: AccuracySample[], start: number, key: "training" | "relearning", label: string) {
    const lastTurn = series.at(-1)?.turn ?? 1;
    return series.map(sample => ({
      x: start + 0.12 + 0.76 * (sample.turn - 1) / Math.max(1, lastTurn - 1),
      label: `${label} · practice move ${sample.turn} · ${sample.matched} of ${sample.total}`,
      [key]: accuracy(sample),
    }));
  }

  const trainingPoints = practicePoints(training, 0, "training", "Training");
  const relearningPoints = practicePoints(relearning, 2, "relearning", "Relearning");
  const trialPoints: {x: number; label: string; scramble?: number; fresh?: number}[] = [];
  for (const [sample, x, key, label] of [
    [intact, 1.17, "scramble", "Intact signals"], [scrambled, 1.83, "scramble", "Scrambled signals"],
    [before, 3.17, "fresh", "Before relearning"], [after, 3.83, "fresh", "After relearning"],
  ] as const) {
    if (sample) trialPoints.push({x, label: `${label} · ${sample.matched} of ${sample.total}`, [key]: accuracy(sample)});
  }
  const data = [...trainingPoints, ...relearningPoints, ...trialPoints].sort((a, b) => a.x - b.x);

  return <section className="accuracy-chart" id="accuracy" aria-labelledby="accuracy-title">
    <div className="accuracy-heading">
      <div><h2 id="accuracy-title">Signal accuracy</h2>
        <p>How often did the rover move in the direction the scout intended?</p></div>
      <a href="#experiment">Back to the maze ↑</a>
    </div>
    {data.length > 0 ? <div className="accuracy-plot">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{top: 8, right: 10, bottom: 2, left: 0}}>
          <CartesianGrid vertical={false} stroke="#d5d0c2" />
          <XAxis dataKey="x" type="number" domain={[0, 4]} ticks={[0.5, 1.5, 2.5, 3.5]}
            tickFormatter={value => sections[Math.floor(value)]} tick={{fontSize: 11, fill: "#55594d"}} tickLine={false} />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={value => `${value}%`}
            tick={{fontSize: 11, fill: "#55594d"}} tickLine={false} axisLine={false} width={47} />
          {[1, 2, 3].map(x => <ReferenceLine key={x} x={x} stroke="#c1c0b3" strokeDasharray="3 4" />)}
          <Tooltip labelFormatter={value => data.find(point => point.x === Number(value))?.label ?? ""}
            formatter={value => [`${Math.round(Number(value))}%`, "Signals understood"]}
            contentStyle={{background: "#f7f4eb", border: "1px solid #9e9c8c", fontSize: 12}} />
          <Line dataKey="training" stroke={green} strokeWidth={2.5} dot={false} isAnimationActive={false} />
          <Line dataKey="scramble" stroke={rust} strokeWidth={2.5} dot={{r: 4, fill: rust}} isAnimationActive={false} />
          <Line dataKey="relearning" stroke={green} strokeWidth={2.5} dot={false} isAnimationActive={false} />
          <Line dataKey="fresh" stroke={green} strokeWidth={2.5} dot={{r: 4, fill: green}} isAnimationActive={false} />
          {trainingLatest && <ReferenceDot x={trainingPoints.at(-1)?.x} y={accuracy(trainingLatest)} r={4} fill={green} />}
          {relearningLatest && <ReferenceDot x={relearningPoints.at(-1)?.x} y={accuracy(relearningLatest)} r={4} fill={green} />}
        </LineChart>
      </ResponsiveContainer>
    </div> : <p className="accuracy-empty">The graph starts with the first training move.</p>}
    <dl className="accuracy-numbers">
      <div><dt>Training</dt><dd>{displayPercent(trainingLatest)}</dd>
        <small>{trainingLatest ? `${trainingLatest.matched} of ${trainingLatest.total} recent moves` : "Start training"}</small></div>
      <div><dt>Intact → scrambled</dt><dd>{comparisonText(intact, scrambled)}</dd><small>{changeText(intact, scrambled)}</small></div>
      <div><dt>Relearning</dt><dd>{displayPercent(relearningLatest)}</dd>
        <small>{relearningLatest ? `${relearningLatest.matched} of ${relearningLatest.total} recent moves` : "Practice with the scramble"}</small></div>
      <div><dt>Fresh test · before → after</dt><dd>{comparisonText(before, after)}</dd><small>{changeText(before, after)}</small></div>
    </dl>
    <p className="accuracy-note">Practice uses up to the latest 20 moves. Each test uses every turn taken so far on its maze.</p>
  </section>;
}
