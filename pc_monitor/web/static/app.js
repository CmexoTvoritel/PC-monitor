// Перевод времени UTC (ISO) в местное время браузера
function localTime(iso, withDate) {
  const d = new Date(iso);
  return withDate ? d.toLocaleString("ru-RU") : d.toLocaleTimeString("ru-RU");
}
function fillLocalTimes() {
  document.querySelectorAll("time[datetime]").forEach(el => {
    el.textContent = localTime(el.getAttribute("datetime"), el.dataset.date !== undefined);
  });
}
document.addEventListener("DOMContentLoaded", fillLocalTimes);

const COLORS = { cpu: "#2563eb", ram: "#0d9488", raw: "#b8bfc9", limit: "#c62828" };

function makeChart(canvas, color, opts = {}) {
  return new Chart(canvas, {
    type: "line",
    data: { datasets: [
      { label: "Сырой отсчёт", data: [], borderColor: COLORS.raw, borderWidth: 1, pointRadius: 0, hidden: !!opts.noRaw },
      { label: "Скользящее среднее", data: [], borderColor: color, borderWidth: 2, pointRadius: 0 },
      { label: "Порог", data: [], borderColor: COLORS.limit, borderWidth: 1.5, borderDash: [6, 4], pointRadius: 0 },
    ]},
    options: {
      animation: false, parsing: false, normalized: true, maintainAspectRatio: false,
      interaction: { mode: "nearest", axis: "x", intersect: false },
      plugins: {
        legend: { labels: { boxWidth: 14, boxHeight: 2 } },
        decimation: { enabled: true, algorithm: "lttb", samples: 600 },
        tooltip: { callbacks: { title: items => localTime(new Date(items[0].parsed.x).toISOString(), opts.withDate) } },
      },
      scales: {
        x: { type: "linear", ticks: { maxTicksLimit: 7, callback: v => new Date(v).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit", second: opts.seconds ? "2-digit" : undefined }) } },
        y: { min: 0, max: 100, ticks: { callback: v => v + " %" } },
      },
    },
  });
}

function setThreshold(chart, value) {
  const xs = chart.data.datasets[1].data;
  chart.data.datasets[2].data = xs.length ? [{ x: xs[0].x, y: value }, { x: xs[xs.length - 1].x, y: value }] : [];
}
