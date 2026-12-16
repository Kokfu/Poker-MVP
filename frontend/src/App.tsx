import { useEffect, useState } from "react";
import { AnalysisResults } from "./components/AnalysisResults";
import { CardSelector } from "./components/CardSelector";
import { DeckVisualizer } from "./components/DeckVisualizer";
import { InputForm } from "./components/InputForm";
import { Simulator } from "./components/Simulator";
import Coach from "./Coach";
import Drills from "./Drills";
import PracticeTable from "./PracticeTable";
import MultiwayPractice from "./MultiwayPractice";
import Match from "./Match";
import Replay from "./Replay";
import type { Analysis } from "./types";

type Tab = "analyzer" | "coach" | "drills" | "practice" | "multiway" | "simulator" | "match" | "replay";
const TABS: [Tab, string][] = [["coach", "Coach"], ["drills", "Drills"], ["practice", "Practice table"], ["multiway", "6-max practice"], ["analyzer", "Equity calculator"], ["simulator", "Bot simulator"], ["match", "Bot match"], ["replay", "Replay"]];

type Route = Tab | "drills/leaks";

export function routeFromHash(hash: string): Route {
  if (hash === "#drills/leaks") return "drills/leaks";
  return TABS.find(([item]) => hash === `#${item}`)?.[0] ?? "coach";
}

export function hashForRoute(route: Route): string {
  return route === "coach" ? "" : `#${route}`;
}

export default function App() {
  const [route, setRoute] = useState(() => routeFromHash(window.location.hash));
  const tab: Tab = route === "drills/leaks" ? "drills" : route;
  useEffect(() => {
    const syncRoute = () => setRoute(routeFromHash(window.location.hash));
    window.addEventListener("hashchange", syncRoute);
    window.addEventListener("popstate", syncRoute);
    syncRoute();
    return () => {
      window.removeEventListener("hashchange", syncRoute);
      window.removeEventListener("popstate", syncRoute);
    };
  }, []);
  const [cards, setCards] = useState<(string | null)[]>(Array(7).fill(null));
  const [form, setForm] = useState({
    pot: "100",
    amount_to_call: "40",
    hero_stack: "850",
    iterations: "50000",
    opponents: "1",
    position: "",
    action_history: "",
  });
  const [result, setResult] = useState<Analysis>();
  const [error, setError] = useState("");

  function navigate(next: Route) {
    const url = new URL(window.location.href);
    const hash = hashForRoute(next);
    if (url.hash !== hash) {
      url.hash = hash;
      window.history.pushState(null, "", url);
    }
    setRoute(next);
  }

  async function analyze() {
    setError("");
    if (!cards[0] || !cards[1]) {
      setError("Select both hero cards.");
      return;
    }
    const board = cards.slice(2).filter(Boolean) as string[];
    if (![0, 3, 4, 5].includes(board.length)) {
      setError("Board needs 0, 3, 4, or 5 cards.");
      return;
    }
    try {
      const response = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          hero_cards: cards.slice(0, 2),
          board_cards: board,
          opponents: +form.opponents,
          pot: +form.pot,
          amount_to_call: +form.amount_to_call,
          hero_stack: +form.hero_stack,
          iterations: +form.iterations,
          position: form.position || null,
          action_history: form.action_history || null,
        }),
      });
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail?.[0]?.msg || "Analysis failed");
      }
      setResult(body);
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Analysis failed",
      );
    }
  }

  return (
    <main>
      <header className="app-header">
        <div>
          <h1>Poker Coach</h1>
          <p>Texas Hold’em study tool. Enter your cards, get advice, and learn how your opponents play.</p>
        </div>
        <p className="app-note">Manual Coach entry and play-chip practice.</p>
      </header>
      <nav className="app-nav" aria-label="Poker tools">
        {TABS.map(([item, label]) => (
          <button key={item} type="button" aria-current={tab === item ? "page" : undefined} className={tab === item ? "is-on" : ""} onClick={() => navigate(item)}>
            {label}
          </button>
        ))}
      </nav>

      {tab === "coach" ? <Coach /> : tab === "drills" ? (
        <Drills view={route === "drills/leaks" ? "leaks" : "drills"} onViewChange={(view) => navigate(view === "leaks" ? "drills/leaks" : "drills")} />
      ) : tab === "practice" ? <PracticeTable /> : tab === "multiway" ? <MultiwayPractice /> : tab === "replay" ? <Replay /> : tab === "match" ? (
        <Match />
      ) : tab === "simulator" ? (
        <Simulator />
      ) : (
        <>
          <div className="grid">
            <CardSelector cards={cards} setCards={setCards} />
            <InputForm form={form} setForm={setForm} />
          </div>
          <DeckVisualizer />
          {error && <p className="error">{error}</p>}
          <button
            className="analyze primary"
            onClick={analyze}
            disabled={!cards[0] || !cards[1]}
          >
            Analyze hand
          </button>
          {result && <AnalysisResults data={result} />}
        </>
      )}
    </main>
  );
}
