import { useEffect, useRef, useState } from "react";
import type { RawSpot } from "./Coach";
import { ACTION_TEXT, type ActionKind, describeLabel } from "./coachText";
import { coachFetch } from "./device";

type Play = { action: ActionKind; amount: number | null };
type Option = { label: string; frequency: number };

/** The solver's advice for the same spot without any reads on the opponent. */
export type Baseline =
  | { status: "loading" | "failed" | "unavailable" }
  | { status: "ready"; advice: Play; chosen: string | null; options: Option[] };

export async function requestBaseline(spot: Omit<RawSpot, "villain_cards">, signal: AbortSignal): Promise<Baseline> {
  const body = JSON.stringify({ ...spot, villain_cards: null, opponent: null, exploit: false });
  const headers = { "Content-Type": "application/json" };
  // The server can only stop a speculative solve, and it answers one without a body. Solve that
  // way first, so leaving the spot frees the CPU for the main advice, then read the cached answer.
  await coachFetch("/api/coach/advise", {
    method: "POST", headers: { ...headers, "X-Coach-Speculative": "1" }, body, signal,
  }).then((response) => response.body?.cancel()).catch(() => { /* The next request reports a real failure. */ });
  signal.throwIfAborted();
  const response = await coachFetch("/api/coach/advise", { method: "POST", headers, body, signal });
  const result = await response.json();
  signal.throwIfAborted();
  if (!response.ok || result.status !== "hero_to_act") throw new Error("Could not load the GTO-style play.");
  // The rule-based fallback is not solver advice, so it must not be labelled as such.
  if (result.explanation?.source === "fallback" || !result.explain) return { status: "unavailable" };
  return { status: "ready", advice: result.advice, chosen: result.explain.chosen, options: result.explain.options };
}

/**
 * Load the unadjusted advice for `result` once it is on screen. It only ever changes its own state,
 * so a late or failed answer cannot touch the main advice. `busy` is true while the main advice is
 * being requested: that stops this request at once, and restarts it if the hand stays on this spot.
 */
export function useBaseline(result: object | undefined, spot: Omit<RawSpot, "villain_cards">, wanted: boolean, busy: boolean) {
  const [loaded, setLoaded] = useState<{ result: object; value: Baseline }>();
  const [attempt, setAttempt] = useState(0);
  const settled = useRef<object | undefined>(undefined);

  useEffect(() => {
    if (!result || !wanted || busy || settled.current === result) return;
    const request = new AbortController();
    requestBaseline(spot, request.signal).then((value) => {
      if (request.signal.aborted) return;
      settled.current = result;
      setLoaded({ result, value });
    }).catch(() => {
      if (!request.signal.aborted) setLoaded({ result, value: { status: "failed" } });
    });
    return () => request.abort();
  }, [result, spot, wanted, busy, attempt]);

  const baseline: Baseline | undefined = !wanted ? undefined
    : loaded && loaded.result === result ? loaded.value : { status: "loading" };
  return { baseline, retry: () => { setLoaded(undefined); setAttempt((current) => current + 1); } };
}

export function comparePlays(baseline: Play, adjusted: Play): string {
  if (baseline.action !== adjusted.action) return "different action";
  return baseline.amount === adjusted.amount ? "same play" : "same action, different amount";
}

const percent = (options: Option[], label: string) =>
  Math.round(100 * (options.find((option) => option.label === label)?.frequency ?? 0));

/** One row per option in either mix. `change` is the difference of the rounded percentages shown. */
export function mixRows(baseline: Option[] | undefined, adjusted: Option[]) {
  const labels = [...new Set([...adjusted, ...(baseline ?? [])].map((option) => option.label))];
  return labels.map((label) => {
    const after = percent(adjusted, label);
    const before = baseline && percent(baseline, label);
    return { label, before, after, change: before === undefined ? undefined : after - before };
  });
}

/**
 * How often the shown play is in the GTO-style mix. The play is one random pick, so without this a
 * hand that folds 72% of the time could read as a plain "Call".
 */
export function pickNote(options: Option[], chosen: string | null): string {
  if (!options.some((option) => option.label === chosen)) return "";
  const most = options.reduce((best, option) => option.frequency > best.frequency ? option : best);
  const share = ` (${percent(options, chosen!)}%)`;
  return most.label === chosen || percent(options, most.label) === percent(options, chosen!) ? share
    : `${share}, more often ${describeLabel(most.label)} (${percent(options, most.label)}%)`;
}

/** The GTO-style play, shown right under the adjusted recommendation. */
export function BaselinePlay({ baseline, adjusted, busy, onRetry }: {
  baseline: Baseline; adjusted: Play; busy: boolean; onRetry: () => void;
}) {
  return (
    <div className="coach-baseline">
      <p role="status">GTO-style (no reads): {baseline.status === "ready" ? <>
        <strong>{ACTION_TEXT[baseline.advice.action]}{baseline.advice.amount ? ` ${baseline.advice.amount}` : ""}</strong>
        {pickNote(baseline.options, baseline.chosen)}
        {" · "}{comparePlays(baseline.advice, adjusted)}
      </> : baseline.status === "loading" ? "working it out…"
        : baseline.status === "failed" ? "could not be loaded."
        : "not available for this spot."}</p>
      {baseline.status === "failed" && <button type="button" className="link-button" disabled={busy} onClick={onRetry}>Try again</button>}
    </div>
  );
}

/** How often each option is played without and with the reads. */
export function MixComparison({ baseline, adjusted }: { baseline: Baseline; adjusted: Option[] }) {
  if (adjusted.length === 0 || baseline.status === "failed" || baseline.status === "unavailable") return null;
  const waiting = <span aria-label="Loading">…</span>;
  return (
    <div className="coach-mix">
      <table className="coach-profile-reads">
        <caption>What the reads change</caption>
        <thead><tr>
          <th scope="col">Action</th>
          <th scope="col">GTO-style (no reads)</th>
          <th scope="col">Adjusted</th>
          <th scope="col">Change</th>
        </tr></thead>
        <tbody>{mixRows(baseline.status === "ready" ? baseline.options : undefined, adjusted).map(({ label, before, after, change }) => (
          <tr key={label}>
            <th scope="row">{describeLabel(label)}</th>
            <td>{before === undefined ? waiting : `${before}%`}</td>
            <td><strong>{after}%</strong></td>
            <td>{change === undefined ? waiting : change === 0 ? "0" : change > 0 ? `+${change}` : `−${-change}`}</td>
          </tr>
        ))}</tbody>
      </table>
      <p className="muted"><small>Change is in percentage points. Each play is one pick from its mix, so compare the percentages too. GTO-style is the solver without reads on this opponent. It is an approximation: a few bet sizes, one street at a time.</small></p>
    </div>
  );
}
