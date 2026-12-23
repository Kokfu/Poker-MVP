export type ActionKind = "fold" | "check" | "call" | "bet" | "raise" | "all_in";

export const ACTION_TEXT: Record<ActionKind, string> = { fold: "Fold", check: "Check", call: "Call", bet: "Bet", raise: "Raise to", all_in: "All-in" };

/** "raise_250" -> "Raise to 250", "all_in" -> "All-in". */
export function describeLabel(label: string): string {
  const [kind, amount] = label.split("_");
  if (label === "all_in") return "All-in";
  if (amount) return `${kind === "bet" ? "Bet" : "Raise to"} ${amount}`;
  return kind[0].toUpperCase() + kind.slice(1);
}
