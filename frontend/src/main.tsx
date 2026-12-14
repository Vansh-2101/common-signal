import { lazy, StrictMode, Suspense, useEffect, useRef, useState, type CSSProperties } from "react";
import { createRoot } from "react-dom/client";
import type { AccuracySample } from "./AccuracyChart";
import { Intro, SiteHeader } from "./Intro";
import "./style.css";

type Cell = [number, number];
type Move = "North" | "East" | "South" | "West";
type Signal = "A" | "B" | "C" | "D";
type Feedback = "reached" | "new_tile" | "revisited" | "blocked";
type ScoreChange = {before: number; after: number};
type ScoreUpdate = {target: number; match_feedback: number; maze_adjustment: number; rate: number;
  scout: ScoreChange; rover: ScoreChange; scout_explored: boolean; rover_explored: boolean};
type Turn = {turn: number; sent: Signal; received: Signal; move: Move; desired: Move; to: Cell;
  feedback: Feedback; reward: number; matched: boolean; recovery: boolean; score_update?: ScoreUpdate};
type Training = {moves: number; agreed: number; done: boolean; completed_mazes: number; solved_mazes: number};
type Maze = {number: number; board: string[]; start: Cell; goal: Cell; position: Cell;
  limit: number; shortest: number; trace: Turn[]; status: "active" | "reached" | "finished"};
type Code = {scout_code: Record<Move, Signal | null>; rover_code: Record<Signal, Move | null>;
  scores: {scout: number[][]; rover: number[][]; recent_matches: number; recent_turns: number};
  accuracy: AccuracySample[]};
type Recovery = Code & {moves: number; agreed: number; done: boolean; training: Maze;
  before: Maze | null; after: Maze | null};
type CodeCheck = Pick<Turn, "desired" | "sent" | "received" | "move" | "matched">;
type Lab = Code & {id: string; seed: number; training: Training; training_maze: Maze; maze: Maze | null;
  untrained_maze: Maze | null; scrambled_maze: Maze | null; receiver_wiring: Record<Signal, Signal> | null;
  batch: {total: number; solved: Record<"untrained" | "trained" | "scrambled", number>} | null;
  recovery: Recovery | null;
  code_checks: Record<"learned" | "scrambled" | "adapted", CodeCheck[] | null>};
type Action = "train" | "move" | "new_maze" | "return_to_training" | "scramble" | "evaluate_batch"
  | "recover" | "recover_train" | "recover_test" | "recover_move";

const arrows: Record<Move, string> = {North: "↑", East: "→", South: "↓", West: "←"};
const AccuracyChart = lazy(() => import("./AccuracyChart").then(module => ({default: module.AccuracyChart})));
const moves = Object.keys(arrows) as Move[];
const letters: Signal[] = ["A", "B", "C", "D"];
const feedback: Record<Feedback, string> = {
  reached: "Target reached", new_tile: "New tile", revisited: "Tile revisited", blocked: "Hit a wall",
};
const stages = [
  {name: "Learn a code", title: "Watch them agree on a code", detail: "Start training to see the scout try letters and the rover try directions. Pause and choose One move to see exactly what they learned."},
  {name: "Compare pairs", title: "See what practice changed", detail: "Run both pairs on the same new maze. Can the pair that practiced reach the goal?"},
  {name: "Scramble", title: "Change the letters in transit", detail: "The same ten directions go through the scramble. Look at how many dots stay green."},
  {name: "Relearn", title: "Watch the code adapt", detail: "The wiring stays fixed while the two robots practice with new mazes. Watch whether more of their signals are understood."},
  {name: "Test recovery", title: "Measure what stuck", detail: "Run the old and adapted codes through the same scramble on a maze neither has seen. Learning is frozen for both runs."},
];

async function act(id: string | undefined, payload: object): Promise<Lab> {
  const response = await fetch(id ? "/api/lab/" + id : "/api/lab", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Could not reach the lab.");
  return body;
}

function Arena({maze, starting}: {maze?: Maze; starting: boolean}) {
  const width = maze?.board[0].length ?? 9, height = maze?.board.length ?? 7;
  const board = maze?.board ?? Array.from({length: height}, () => ".".repeat(width));
  const path = maze ? [maze.start, ...maze.trace.map(turn => turn.to)] : [];
  const at = ([x, y]: Cell) => ({left: ((x + .5) / width * 100) + "%", top: ((y + .5) / height * 100) + "%"});
  return <div className="arena" role={maze ? "img" : undefined}
    aria-label={maze ? `Rover at column ${maze.position[0] + 1}, row ${maze.position[1] + 1}. Target at column ${maze.goal[0] + 1}, row ${maze.goal[1] + 1}.` : undefined}
    style={{"--cols": width, "--rows": height} as CSSProperties}>
    <div className="cells">{board.flatMap((row, y) => [...row].map((tile, x) =>
      <div key={y * width + x} className={tile === "#" ? "cell wall" :
        "cell" + (path.some(([px, py]) => px === x && py === y) ? " visited" : "")} />))}</div>
    {maze ? <>
      <div className="target" style={at(maze.goal)}><i /><b /></div>
      <div className="rover" style={at(maze.position)}><i /><i /></div>
    </> : <div className="arena-idle">
      <button className="primary" form="training-start" disabled={starting}>Start training <span aria-hidden="true">→</span></button>
      <p>Start with two untrained robots.</p>
    </div>}
  </div>;
}

function Protocol({code, wiring}: {code?: Code; wiring?: Lab["receiver_wiring"]}) {
  return <details className="protocol">
    <summary>Their current code</summary>
    <table><thead><tr><th>Scout wants</th><th>Sends</th>{wiring && <th>Receives</th>}<th>Rover reads as</th></tr></thead>
      <tbody>{moves.map(direction => {
        const signal = code?.scout_code[direction];
        const received = signal && (wiring ? wiring[signal] : signal);
        const response = received ? code?.rover_code[received] : null;
        return <tr key={direction}><th>{arrows[direction]} {direction}</th><td>{signal ? <b className="token">{signal}</b> : "—"}</td>
          {wiring && <td>{received ? <b className="token rewired">{received}</b> : "—"}</td>}
          <td className={response === direction ? "matched" : ""}>{response ?? "—"}</td></tr>;
      })}</tbody>
    </table>
  </details>;
}

function SignalFlow({latest, showDelivery = false}: {latest?: Turn; showDelivery?: boolean}) {
  const delivery = showDelivery || (latest && latest.received !== latest.sent);
  return <>
    <div className="flow">
      <div><span>Scout wants</span><strong>{latest ? arrows[latest.desired] + " " + latest.desired : "—"}</strong></div>
      <div className="signal-link"><span>{delivery ? "Sent → received" : "Signal"}</span>
        <strong className="token big-token" key={latest?.turn}>{latest && delivery
          ? `${latest.sent} → ${latest.received}` : latest?.sent ?? "—"}</strong></div>
      <div><span>Rover moves</span><strong>{latest ? arrows[latest.move] + " " + latest.move : "—"}</strong></div>
    </div>
  </>;
}

function formatScore(value: number, decimals = 4) {
  return (value < 0 ? "−" : "+") + Math.abs(value).toFixed(decimals);
}

function ScoreTable({name, rows, columns, scores, chosenRow, chosenColumn}: {
  name: string; rows: string[]; columns: string[]; scores: number[][]; chosenRow?: string; chosenColumn?: string;
}) {
  return <table className="score-table">
    <caption>{name}</caption>
    <thead><tr><td />{columns.map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
    <tbody>{rows.map((row, rowIndex) => {
      const values = scores[rowIndex];
      const topIndex = values.indexOf(Math.max(...values));
      return <tr key={row}><th scope="row">{row}</th>{values.map((score, columnIndex) => {
        const used = row === chosenRow && columns[columnIndex] === chosenColumn;
        const top = columnIndex === topIndex;
        return <td key={columns[columnIndex]} className={used ? "score-used" : top ? "score-top" : ""}
          title={`${score}${used ? " · updated this turn" : ""}${top ? " · current favorite" : ""}`}>
          {formatScore(score)}{used && <span className="sr-only">, updated this turn</span>}
          {top && <span className="sr-only">, current favorite</span>}
        </td>;
      })}</tr>;
    })}</tbody>
  </table>;
}

function ScoreInspector({scores, latest}: {scores: Code["scores"]; latest?: Turn}) {
  const update = latest?.score_update;
  return <section className="score-inspector" aria-label="Live score tables">
    <h3>Live score tables</h3>
    <p className="score-accuracy">{scores.recent_turns > 0
      ? <><strong>{scores.recent_matches} of {scores.recent_turns}</strong> recent signals understood.</>
      : "Recent signal accuracy appears after the first move."}</p>
    <p>The highest score in a row is the current favorite. During training, the agents sometimes try another choice.</p>
    {latest && update ? <div className="score-change">
      <div><strong>Scout · {latest.desired} → {latest.sent}</strong>
        <span>{formatScore(update.scout.before)} → {formatScore(update.scout.after)}</span>
        {update.scout_explored && <small>Random trial</small>}</div>
      <div><strong>Rover · {latest.received} → {latest.move}</strong>
        <span>{formatScore(update.rover.before)} → {formatScore(update.rover.after)}</span>
        {update.rover_explored && <small>Random trial</small>}</div>
      <p>{latest.matched ? "Direction matched" : "Direction mismatched"} ({formatScore(update.match_feedback, 2)})
        {" · "}{feedback[latest.feedback]} ({formatScore(update.maze_adjustment, 3)})</p>
      <p>Both scores move {Math.round(update.rate * 100)}% of the way toward {formatScore(update.target, 3)}.</p>
      <details><summary>Full-precision update</summary>
        <p>New score = old score + {update.rate} × (feedback − old score)</p>
        <p>Feedback <code>{update.target}</code></p>
        <p>Scout <code>{update.scout.before} → {update.scout.after}</code></p>
        <p>Rover <code>{update.rover.before} → {update.rover.after}</code></p>
      </details>
    </div> : <p className="score-wait">Step one move to see which two cells are updated.</p>}
    <ScoreTable name="Scout · direction wanted → letter sent" rows={moves} columns={letters} scores={scores.scout}
      chosenRow={update ? latest?.desired : undefined} chosenColumn={update ? latest?.sent : undefined} />
    <ScoreTable name="Rover · letter received → direction tried" rows={letters} columns={moves} scores={scores.rover}
      chosenRow={update ? latest?.received : undefined} chosenColumn={update ? latest?.move : undefined} />
    <p className="score-legend"><span>Current favorite</span><span>Updated this turn</span></p>
  </section>;
}

function Telemetry({maze, wiring, code}: {maze?: Maze; wiring?: Lab["receiver_wiring"]; code?: Code}) {
  const latest = maze?.trace.at(-1);
  const reward = wiring ? undefined : latest?.reward;
  return <aside className="telemetry" aria-label="Live move details">
    <div className="section-bar"><h2>{code ? "Move details" : "Inside a move"}</h2>
      <span>{code && latest ? `TURN ${latest.turn}` : ""}</span></div>
    <SignalFlow latest={latest} showDelivery />
    <div className={"feedback-strip " + (latest?.feedback ?? "")}>
      <div><strong>{latest ? feedback[latest.feedback] : "Waiting for the first move"}</strong>
        {latest && <small>{latest.recovery ? "Scout tried a less-used exit · " : ""}
          {latest.matched ? "Signal understood" : "Rover interpreted the signal differently"}</small>}</div>
      {code && reward !== undefined && <div className="navigation-reward"><small>Navigation reward</small>
        <b className={reward < 0 ? "negative-reward" : ""}>{formatScore(reward, 2)}</b></div>}
    </div>
    {code && <ScoreInspector scores={code.scores} latest={latest} />}
    {code && <Protocol code={code} wiring={wiring} />}
    {code && <details className="history"><summary>Move history</summary>
    <div className="history-scroll">
      {!latest && <p>Scout signals and rover moves will appear here.</p>}
      {maze?.trace.slice().reverse().map(turn => <div className="log-row" key={turn.turn}>
        <span>{String(turn.turn).padStart(2, "0")}</span><b className="token">{turn.sent}{wiring && ` → ${turn.received}`}</b>
        <strong>{arrows[turn.move]} {turn.move}</strong><small>{feedback[turn.feedback]}</small>
      </div>)}
    </div></details>}
  </aside>;
}

function agreement(maze: Maze) {
  return maze.trace.filter(turn => turn.matched).length;
}

function trialAccuracy(maze?: Maze | null): AccuracySample | undefined {
  const turns = maze?.trace.length;
  return maze && turns ? {turn: turns, total: turns, matched: agreement(maze)} : undefined;
}

function Trial({maze, name, caption, variant}: {
  maze: Maze; name: string; caption: string; variant: string;
}) {
  return <article className={`trial ${variant}`}>
    <header><div><h3>{name}</h3><p>{caption}</p></div>
      <span className={`trial-status ${maze.status}`} role="status">{maze.status === "reached" ? "Goal reached"
        : maze.status === "finished" ? "Time ran out" : maze.trace.length ? "Finding the goal…" : "Ready"}</span></header>
    <div className="board-wrap"><Arena maze={maze} starting={false} /></div>
  </article>;
}

function SignalCheck({checks}: {checks?: Lab["code_checks"]}) {
  const rows = [["learned", "After practice"], ["scrambled", "After scrambling"], ["adapted", "After relearning"]] as const;
  return <section className="signal-check" aria-labelledby="code-check-title">
    <div><h2 id="code-check-title">Did they understand?</h2>
      <p>Same ten directions each time. Green means the rover chose the intended direction.</p></div>
    <div className="check-stages">{rows.map(([key, heading]) => {
      const result = checks?.[key];
      return <div className="check-stage" key={key}>
        <h3>{heading}</h3>
        <ol aria-label={heading}>{Array.from({length: 10}, (_, i) => {
          const probe = result?.[i];
          const label = probe
            ? `Prompt ${i + 1}: ${probe.desired}. Sent ${probe.sent}, received ${probe.received}, tried ${probe.move}. ${probe.matched ? "Correct" : "Missed"}.`
            : `Prompt ${i + 1}: waiting.`;
          return <li key={i} className={!probe ? "waiting" : probe.matched ? "correct" : "missed"} title={label}>
            <span aria-hidden="true">{probe ? probe.matched ? "✓" : "×" : ""}</span><span className="sr-only">{label}</span>
          </li>;
        })}</ol>
        <span>{result ? `${result.filter(probe => probe.matched).length} of 10 understood` : "Waiting"}</span>
      </div>;
    })}</div>
  </section>;
}

function Wiring({map}: {map: NonNullable<Lab["receiver_wiring"]>}) {
  return <div className="wiring"><strong>Fixed channel wiring</strong>
    <div>{Object.entries(map).map(([sent, received]) =>
      <span key={sent}><b>{sent}</b> → <b>{received}</b></span>)}</div>
    <p>Each letter on the left arrives as the letter on the right.</p>
  </div>;
}

function Comparison({lab, trained, untrained}: {lab: Lab; trained: Maze; untrained: Maze}) {
  const scrambled = lab.scrambled_maze;
  return <div className="pair" key={trained.number}>
    {!scrambled && <Trial maze={untrained} name="Before practice" caption="The pair starting from scratch" variant="initial" />}
    <Trial maze={trained} name={scrambled ? "Intact signals" : "After practice"}
      caption={scrambled ? "The previous run on this maze" : "The pair that practiced"} variant="trained" />
    {scrambled && <Trial maze={scrambled} name="Scrambled signals" caption="The same trained pair, with the letters swapped" variant="scrambled" />}
  </div>;
}

function RecoveryComparison({before, after}: {before: Maze; after: Maze}) {
  return <div className="pair" key={before.number}>
    <Trial maze={before} name="Before relearning" caption="Old code, with scrambled letters" variant="scrambled" />
    <Trial maze={after} name="After relearning" caption="Adapted code, with the same scramble" variant="trained" />
  </div>;
}

function App() {
  const [lab, setLab] = useState<Lab>();
  const [running, setRunning] = useState(false);
  const [fast, setFast] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [seed, setSeed] = useState("");
  const [showDetails, setShowDetails] = useState(false);
  const details = useRef<HTMLDetailsElement>(null);
  const working = useRef(false);
  const scrambled = lab?.scrambled_maze;
  const recovery = lab?.recovery;
  const recoveryTesting = recovery?.before != null;
  const testing = lab?.maze != null && !recovery;
  const maze = recovery?.training ?? lab?.training_maze;
  const training = lab?.training;
  const recoveryDone = recovery?.done ?? false;
  const trainingDone = recovery ? recoveryDone : training?.done;
  const active = lab ? testActive(lab) : false;
  const stage = recoveryTesting ? 4 : recovery ? 3 : scrambled ? 2 : testing ? 1 : 0;
  const trainAction = recovery ? "recover_train" : "train";

  function testActive(state: Lab) {
    if (state.recovery?.before) return state.recovery.before.status === "active" || state.recovery.after?.status === "active";
    return state.scrambled_maze ? state.scrambled_maze.status === "active"
      : state.maze?.status === "active" || state.untrained_maze?.status === "active";
  }

  async function update(kind?: Action, count = 1) {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    setError("");
    try {
      const next = await act(kind ? lab?.id : undefined,
        kind ? {kind, count} : seed === "" ? {} : {seed: Number(seed)});
      setLab(next);
      if (kind === "train" && next.training.done) setRunning(false);
      if (kind === "recover_train" && next.recovery?.done) setRunning(false);
      if ((kind === "move" || kind === "recover_move") && !testActive(next)) setRunning(false);
      if (!kind || kind === "recover") setRunning(true);
    } catch (reason) {
      setError((reason as Error).message);
      setRunning(false);
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!running || !lab || busy) return;
    const onTest = testing || recoveryTesting;
    const kind = onTest ? recoveryTesting ? "recover_move" : "move" : trainAction;
    const moves = recovery?.moves ?? lab.training.moves;
    const delay = onTest ? 320 :
      maze?.status !== "active" ? (fast ? 330 : 900) : fast ? 105 : moves < 8 ? 630 : 210;
    const timer = window.setTimeout(() => void update(kind, !onTest && fast ? 8 : 1), delay);
    return () => window.clearTimeout(timer);
  }, [lab, running, busy, fast, testing, recoveryTesting, trainAction, maze, recovery]);

  function fresh() {
    setRunning(false);
    setFast(false);
    void update();
  }

  function transition(kind: Action) {
    setRunning(false);
    if (kind === "recover") setFast(false);
    void update(kind);
  }

  return <>
    <SiteHeader lab>
      {lab && <button className="quiet" disabled={busy} onClick={fresh}>Restart training</button>}
    </SiteHeader>
    <main className="shell lab-page">
      <section className="lab-intro">
        <h1>The lab<span>.</span></h1>
        <p>The scout sends a letter. The rover decides which way to move.</p>
      </section>
      <ol className="phase-track" aria-label="Experiment phase">
        {stages.map(({name}, index) =>
          <li key={name} className={stage === index ? "selected" : stage > index ? "complete" : ""}
            aria-current={stage === index ? "step" : undefined}><span>{index + 1}</span>{name}</li>)}
      </ol>
      <section className="stage-guide" id="experiment" aria-labelledby="stage-help">
        <div><h2 id="stage-help">{stages[stage].title}</h2><p>{stages[stage].detail}</p></div>
        <a href="#how-it-works" onClick={() => { if (details.current) details.current.open = true; }}>How it works ↓</a>
      </section>
      {error && <p role="alert" className="error">{error}</p>}
      {lab && <SignalCheck checks={lab.code_checks} />}
      {recoveryTesting && recovery?.before && recovery.after ? <section className="experiment" aria-labelledby="recovery-title">
        <div className="experiment-head">
          <div><h2 id="recovery-title">Did the new code work?</h2>
            <p>Same fresh maze. Same scramble. Learning is paused.</p></div>
          <div className="actions">
            {active && <>
              <button className="primary" disabled={busy && !running}
                onClick={() => setRunning(!running)}>{running ? "Pause" : "Run recovery test"}</button>
              <button disabled={running || busy} onClick={() => void update("recover_move")}>One turn</button>
            </>}
            <button disabled={busy} onClick={() => transition("recover_test")}>Another fresh maze</button>
          </div>
        </div>
        <RecoveryComparison before={recovery.before} after={recovery.after} />
      </section> : testing && lab?.maze && lab.untrained_maze ? <section className="experiment" aria-labelledby="experiment-title">
        <div className="experiment-head">
          <div><h2 id="experiment-title">{scrambled ? "What if the code changes?" : "Same maze. Two starting points."}</h2>
            <p>Both runs start on the same maze. Learning is paused.</p></div>
          <div className="actions">
            {active && <>
              <button className="primary" disabled={busy && !running}
                onClick={() => setRunning(!running)}>{running ? "Pause" : scrambled ? "Run scrambled pair" : "Run both pairs"}</button>
              <button disabled={running || busy} onClick={() => void update("move")}>One turn</button>
            </>}
            {!active && !scrambled && <button className="primary" disabled={busy}
              onClick={() => transition("scramble")}>Scramble signals <span aria-hidden="true">→</span></button>}
            {!active && scrambled &&
              <button className="primary" disabled={busy} onClick={() => transition("recover")}>
                Relearn live <span aria-hidden="true">→</span></button>}
            <button disabled={busy} onClick={() => transition("new_maze")}>New maze</button>
            {!training?.done && <button disabled={busy} onClick={() => transition("return_to_training")}>Back to training</button>}
          </div>
        </div>
        <Comparison lab={lab} trained={lab.maze} untrained={lab.untrained_maze} />
      </section> : <>
      <div className="workbench">
        <section className="console">
          <header className="section-bar">
            <h2>{recovery ? "Relearning maze" : "Training maze"}</h2>
            <span className={running ? "learning-live" : ""}>{trainingDone ? "PRACTICE COMPLETE" : running ? "LEARNING LIVE" : lab ? "PAUSED" : "READY"}</span>
          </header>
          {!lab && <div className="board-wrap"><Arena starting={busy} /></div>}
          <div className="control-strip">
            {!lab || !maze || !training ? <form id="training-start" onSubmit={event => {event.preventDefault(); fresh();}}>
              <details className="seed-options"><summary>Repeat a run</summary>
                <label>Seed <input type="number" min="0" max="4294967295" value={seed} placeholder="Random"
                  onChange={event => setSeed(event.target.value)} /></label>
              </details>
            </form> : <>
              <div className="actions">
                {!trainingDone && <>
                  <button className="primary" onClick={() => setRunning(!running)}>{running ? "Pause" : recovery ? "Resume relearning" : "Resume training"}</button>
                  <button disabled={running || busy} onClick={() => void update(trainAction)}>
                    {maze.status !== "active" ? "Next practice maze" : "One move"}</button>
                </>}
                {recoveryDone && <button className="primary" disabled={busy} onClick={() => transition("recover_test")}>
                  Test recovery on a fresh maze <span aria-hidden="true">→</span></button>}
                {!recovery && training.completed_mazes > 0 && <button className={training.done ? "primary" : ""}
                  disabled={busy} onClick={() => transition("new_maze")}>Test on a fresh maze <span aria-hidden="true">→</span></button>}
              </div>
              {!trainingDone && <label className="pace"><input type="checkbox" checked={fast}
                onChange={event => setFast(event.target.checked)} />{recovery ? "Faster relearning" : "Faster training"}</label>}
            </>}
          </div>
          {lab && maze && <div className="board-wrap" key={maze.number}><Arena maze={maze} starting={busy} /></div>}
          <div className="arena-footer">
            <div className="legend"><span><i />Rover</span><span><i className="target-dot" />Target</span><span><i className="wall-dot" />Wall</span></div>
            {maze && maze.status !== "active" && <span className="mono">{maze.status === "reached" ? "Goal reached" : "Time ran out"}</span>}
          </div>
        </section>
        <Telemetry maze={maze} wiring={recovery ? lab?.receiver_wiring : null} />
      </div>
      </>}
      <details className="lab-details fold" id="how-it-works" ref={details}
        onToggle={event => setShowDetails(event.currentTarget.open)}>
        <summary>How it works</summary>
        <p>The scout learns which direction to try from nearby walls, the target’s direction and tiles already visited. The rover learns what to do with each signal. They earn feedback for matching moves, exploring, and reaching the target.</p>
        <p>The dot check asks the scout for the same ten directions in the same order. The scout chooses which letter to send and the rover chooses a move. The check updates neither agent and never moves the rover on the board.</p>
        {recovery && <p>Recovery updates the scout’s encoding and the rover’s decoding through the fixed scramble.
          The fresh test compares the old and adapted codes on the same unseen layout with learning turned off.</p>}
        {testing && lab?.maze && <p>Shortest possible route on this maze: {lab.maze.shortest} turns.</p>}
        {lab && <p>Run seed {lab.seed} · {training?.moves} training moves · {training?.solved_mazes} of {training?.completed_mazes} training mazes solved</p>}
        {showDetails && <>
          {lab?.receiver_wiring && <Wiring map={lab.receiver_wiring} />}
          <Suspense fallback={<p>Loading accuracy graph…</p>}>
            <AccuracyChart training={lab?.accuracy ?? []} intact={trialAccuracy(lab?.maze)}
              scrambled={trialAccuracy(scrambled)} relearning={recovery?.accuracy ?? []}
              before={trialAccuracy(recovery?.before)} after={trialAccuracy(recovery?.after)} />
          </Suspense>
          {lab && <Telemetry maze={maze} code={recovery ?? lab} wiring={recovery ? lab.receiver_wiring : null} />}
          {scrambled && scrambled.status !== "active" && !lab?.batch &&
            <button className="batch" disabled={busy} onClick={() => transition("evaluate_batch")}>Test 32 more mazes</button>}
          {lab?.batch && <section className="batch" aria-label="Batch results">
            <h3>Across {lab.batch.total} additional fresh mazes</h3>
            <div className="results-band">{(["untrained", "trained", "scrambled"] as const).map(name => <div key={name}>
              <span>{name === "untrained" ? "Untrained pair" : name === "trained" ? "Trained, intact" : "Trained, scrambled"}</span>
              <strong>{lab.batch!.solved[name]}<small> / {lab.batch!.total} solved</small></strong>
            </div>)}</div>
          </section>}
        </>}
      </details>
    </main>
  </>;
}

const labPage = /^\/lab\/?$/.test(window.location.pathname);
document.title = labPage ? "The Lab · Common Signal" : "Common Signal · Can two robots learn to talk?";
createRoot(document.getElementById("root")!).render(<StrictMode>{labPage ? <App /> : <Intro />}</StrictMode>);
