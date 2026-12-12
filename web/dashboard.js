import { scenarios, selectedPump } from "./scenarios.js";

const byId = (id) => document.getElementById(id);
const pumpButtons = byId("pumps");
const preview = byId("preview");
const canvas = byId("chart");
const metrics = [
  ["Температура", "°C", 75],
  ["Виброскорость", "мм/с", 4.5],
  ["Давление", "бар", 2, "below"],
  ["Ток", "А", 25],
];
let pump = selectedPump(4);
const number = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });

for (const [index, scenario] of scenarios.entries()) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = String(index + 1).padStart(2, "0");
  button.setAttribute("aria-label", `Насос ${index + 1} · ${scenario.label}`);
  button.addEventListener("click", () => {
    pump = index + 1;
    render();
    const url = new URL(location.href);
    url.searchParams.set("pump", pump);
    history.replaceState(null, "", url);
  });
  pumpButtons.append(button);
}

function trend() {
  const context = canvas.getContext("2d");
  const { width, height } = canvas.getBoundingClientRect();
  const scale = window.devicePixelRatio || 1;
  canvas.width = width * scale;
  canvas.height = height * scale;
  context.scale(scale, scale);
  const base = scenarios[pump - 1].values[1];
  const color = base > 4.5 ? "#ffcd91" : "#b9f1d8";
  const margin = 30;
  const ceiling = Math.ceil((base + 1.7) / 2) * 2;
  const plotBottom = height - 19;
  context.font = "10px Consolas, monospace";
  context.fillStyle = "#9cacae";
  context.strokeStyle = "#2b383b";
  for (const fraction of [0, 0.5, 1]) {
    const y = 10 + fraction * (plotBottom - 10);
    context.beginPath();
    context.moveTo(margin, y);
    context.lineTo(width, y);
    context.stroke();
    context.fillText(number.format(ceiling * (1 - fraction)), 0, y + 3);
  }
  context.fillText("−10 мин", margin, height - 3);
  context.fillText("сейчас", width - 37, height - 3);
  const points = Array.from({ length: 41 }, (_, index) => {
    const sample = base + Math.sin(index * 0.39) * 0.38 + Math.sin(index * 1.73) * 0.2;
    return [margin + (width - margin) * index / 40, plotBottom - sample / ceiling * (plotBottom - 10)];
  });
  context.beginPath();
  points.forEach(([x, y], i) => i ? context.lineTo(x, y) : context.moveTo(x, y));
  context.strokeStyle = color;
  context.lineWidth = 2;
  context.stroke();
  context.lineTo(width, plotBottom);
  context.lineTo(margin, plotBottom);
  const gradient = context.createLinearGradient(0, 10, 0, plotBottom);
  gradient.addColorStop(0, `${color}40`);
  gradient.addColorStop(1, `${color}03`);
  context.fillStyle = gradient;
  context.fill();
  canvas.setAttribute("aria-label", `Смоделированный график виброскорости за 10 минут. Уровень около ${number.format(base)} мм/с`);
}

function sendScenario() {
  preview.contentWindow?.postMessage({ type: "pumpinspect:scenario", pump }, location.origin);
}

function render() {
  const scenario = scenarios[pump - 1];
  [...pumpButtons.children].forEach((button, index) => button.setAttribute("aria-pressed", index === pump - 1));
  byId("pump-tag").textContent = scenario.tag;
  byId("open-scene").href = `viewer.html?pump=${pump}`;
  byId("scenario-title").textContent = scenario.label;
  byId("scenario-status").classList.toggle("normal", pump === 1);
  byId("metrics").replaceChildren(...metrics.map(([label, unit, threshold, direction], index) => {
    const value = scenario.values[index];
    const container = document.createElement("div");
    container.className = "metric";
    const outside = direction === "below" ? value < threshold : value > threshold;
    container.classList.toggle("outside", outside);
    const term = document.createElement("dt");
    const arrow = direction === "below" ? "↓" : "↑";
    term.textContent = outside ? `${label} ${arrow}` : label;
    const definition = document.createElement("dd");
    const suffix = document.createElement("small");
    suffix.textContent = unit;
    definition.append(`${number.format(value)} `, suffix);
    container.append(term, definition);
    return container;
  }));
  sendScenario();
  trend();
}

window.addEventListener("message", (event) => {
  if (event.origin === location.origin && event.source === preview.contentWindow && event.data?.type === "pumpinspect:ready") {
    sendScenario();
  }
});
new ResizeObserver(trend).observe(canvas);
render();

if (["127.0.0.1", "localhost"].includes(location.hostname) || /^\d+\.\d+\.\d+\.\d+$/.test(location.hostname)) {
  fetch("/api/health")
    .then((response) => response.ok ? response.json() : null)
    .then((health) => {
      if (!health?.stand) return;
      byId("cabinet").hidden = false;
      byId("mode-label").textContent = "Стенд подключён";
    })
    .catch(() => {});
}
