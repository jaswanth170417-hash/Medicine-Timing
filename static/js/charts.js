const colors = ["#059669","#0284c7","#e11d48","#d97706","#7c3aed","#64748b"];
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
      {label:data.title,data:data.values,backgroundColor:colors,borderColor:"#059669",tension:.23},
    ]},options:{maintainAspectRatio:false,plugins:{legend:{display:data.type==="doughnut"}},
      ...(data.type==="doughnut" ? {} : {scales:{y:{beginAtZero:true,ticks:{precision:0}}}})}});
  }
}
