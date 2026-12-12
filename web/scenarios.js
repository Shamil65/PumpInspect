export const scenarios = [
  { tag: "AMS-PS-001", label: "Штатный режим", values: [53, 2.1, 6.5, 18], defects: [] },
  { tag: "AMS-PS-002", label: "Перегрев и коррозия", values: [88, 2.8, 6.4, 19], defects: ["rust"] },
  { tag: "AMS-PS-003", label: "Пониженное давление", values: [62, 3.1, 1.4, 22], defects: ["oil"] },
  { tag: "AMS-PS-004", label: "Вибрация и повышенный ток", values: [68, 8.2, 6.3, 29], defects: ["rust", "oil", "crack"] },
];

export function selectedPump(fallback) {
  const value = Number(new URLSearchParams(location.search).get("pump"));
  return Number.isInteger(value) && value >= 1 && value <= scenarios.length ? value : fallback;
}
