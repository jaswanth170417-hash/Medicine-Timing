if (window.Chart) Chart.defaults.animation = false;
const colors = ["#218b7b","#548d99","#ff847c","#d7a34f","#799c8f","#526b70"];
const weekly = document.querySelector("#weekly-data");
if (weekly && window.Chart) {
new Chart(document.querySelector("#weekly-chart"), {type:"bar",data:JSON.parse(weekly.textContent),
options:{maintainAspectRatio:false,scales:{y:{beginAtZero:true,ticks:{precision:0}}}}});
}
const reports = document.querySelector("#report-data");
if (reports && window.Chart) {
for (const [id, data] of Object.entries(JSON.parse(reports.textContent))) {
if (!data.values.some(Boolean)) {
const fallback = document.createElement("p");
fallback.className = "muted";
fallback.textContent = "No activity in this period.";
document.getElementById(id).replaceWith(fallback);
continue;
}
new Chart(document.getElementById(id), {type:data.type,data:{labels:data.labels,datasets:[
{label:data.title,data:data.values,backgroundColor:colors,borderColor:"#218b7b",tension:.23},
]},options:{maintainAspectRatio:false,plugins:{legend:{display:data.type==="doughnut"}},
...(data.type==="doughnut" ? {} : {scales:{y:{beginAtZero:true,ticks:{precision:0}}}})}});
}
}
const activity = document.querySelector("#admin-activity-data");
if (activity && window.Chart) {
new Chart(document.querySelector("#admin-activity-chart"), {
type: "line",
data: JSON.parse(activity.textContent),
options: {
maintainAspectRatio: false,
scales: {y: {beginAtZero: true, ticks: {precision: 0}}},
},
});
}
const adminOverview = document.querySelector("#admin-overview-data");
if (adminOverview && window.Chart) {
new Chart(document.querySelector("#admin-overview-chart"), {
type: "line",
data: JSON.parse(adminOverview.textContent),
options: {
maintainAspectRatio: false,
scales: {y: {beginAtZero: true, ticks: {precision: 0}}},
},
});
}
function updateChartTheme() {
if (!window.Chart) return;
const dark = document.documentElement.dataset.theme === "dark";
const text = dark ? "#cbd5e1" : "#475569";
for (const chart of Object.values(Chart.instances)) {
if (chart.options.plugins.legend) chart.options.plugins.legend.labels.color = text;
for (const scale of Object.values(chart.options.scales || {})) {
scale.ticks.color = text;
scale.grid.color = dark ? "#2d3b51" : "#e2e8f0";
}
chart.update("none");
}
}
updateChartTheme();
document.addEventListener("themechange", updateChartTheme);

if (window.Chart) {
  function recolorCharts() {
    const ink = getComputedStyle(document.documentElement).getPropertyValue('--muted').trim();
    for (const chart of Object.values(Chart.instances)) {
      const legend = chart.options.plugins.legend;
      if (legend && legend.labels) legend.labels.color = ink;
      for (const scale of Object.values(chart.options.scales || {})) {
        if (scale.ticks) scale.ticks.color = ink;
        if (scale.grid) scale.grid.color = ink + '30';
      }
      chart.update('none');
    }
  }
  recolorCharts();
  new MutationObserver(recolorCharts).observe(document.documentElement, {attributes:true,attributeFilter:['data-theme']});
}
