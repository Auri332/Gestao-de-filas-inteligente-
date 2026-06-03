const el = (id) => document.getElementById(id);

let clients = [];

function fmt(n, digits = 2) {
  if (typeof n !== "number" || Number.isNaN(n)) return "-";
  return n.toLocaleString("pt-PT", { maximumFractionDigits: digits });
}

function exampleClients() {
  return [
    { id: "C1", arrival_time: 0, service_time: 10, priority: 2, sla_deadline: 18 },
    { id: "C2", arrival_time: 5, service_time: 25, priority: 5, sla_deadline: 10 },
    { id: "C3", arrival_time: 10, service_time: 5, priority: 3, sla_deadline: 14 },
    { id: "C4", arrival_time: 0, service_time: 15, priority: 4, sla_deadline: 12 },
    { id: "C5", arrival_time: 12, service_time: 20, priority: 2, sla_deadline: 24 },
    { id: "C6", arrival_time: 7, service_time: 8, priority: 5, sla_deadline: 9 },
    { id: "C7", arrival_time: 16, service_time: 6, priority: 1, sla_deadline: 30 },
    { id: "C8", arrival_time: 14, service_time: 12, priority: 4, sla_deadline: 16 },
  ];
}

function setStatus(text, type = "info") {
  const node = el("status");
  node.textContent = text;
  node.dataset.type = type;
}

function updateClient(index, key, value) {
  const next = [...clients];
  if (["arrival_time", "service_time", "sla_deadline"].includes(key)) {
    next[index][key] = value === "" ? "" : Number(value);
  } else if (key === "priority") {
    next[index][key] = Number(value);
  } else {
    next[index][key] = value;
  }
  clients = next;
}

function renderClientEditor() {
  const table = el("clientTable");
  table.innerHTML = "";

  const header = document.createElement("div");
  header.className = "client-row client-header";
  header.innerHTML = `
    <span>Cliente</span>
    <span>Chegada</span>
    <span>Atendimento</span>
    <span>Prioridade</span>
    <span>SLA espera</span>
    <span></span>
  `;
  table.appendChild(header);

  clients.forEach((client, index) => {
    const row = document.createElement("div");
    row.className = "client-row";
    row.innerHTML = `
      <input value="${client.id}" aria-label="Cliente" />
      <input type="number" min="0" step="1" value="${client.arrival_time}" aria-label="Chegada" />
      <input type="number" min="1" step="1" value="${client.service_time}" aria-label="Atendimento" />
      <select aria-label="Prioridade">
        ${[1, 2, 3, 4, 5].map((p) => `<option value="${p}" ${p === client.priority ? "selected" : ""}>${p}</option>`).join("")}
      </select>
      <input type="number" min="0" step="1" value="${client.sla_deadline ?? ""}" placeholder="opcional" aria-label="SLA" />
      <button class="icon-btn" title="Remover cliente">x</button>
    `;

    const [idInput, arrivalInput, serviceInput, priorityInput, slaInput, removeButton] = row.children;
    idInput.addEventListener("input", (event) => updateClient(index, "id", event.target.value));
    arrivalInput.addEventListener("input", (event) => updateClient(index, "arrival_time", event.target.value));
    serviceInput.addEventListener("input", (event) => updateClient(index, "service_time", event.target.value));
    priorityInput.addEventListener("change", (event) => updateClient(index, "priority", event.target.value));
    slaInput.addEventListener("input", (event) => updateClient(index, "sla_deadline", event.target.value));
    removeButton.addEventListener("click", () => {
      clients = clients.filter((_, i) => i !== index);
      renderClientEditor();
    });

    table.appendChild(row);
  });
}

function payloadFromEditor() {
  return {
    counters: Number(el("numBalcoes").value),
    clients: clients.map((client, index) => ({
      id: String(client.id || `C${index + 1}`).trim(),
      arrival_time: Number(client.arrival_time || 0),
      service_time: Number(client.service_time || 1),
      priority: Number(client.priority || 1),
      sla_deadline: client.sla_deadline === "" || client.sla_deadline === null ? null : Number(client.sla_deadline),
    })),
  };
}

async function optimize() {
  setStatus("Calculando Branch and Bound...", "info");
  const res = await fetch("/api/otimizar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payloadFromEditor()),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.erro || "Falha ao otimizar.");
  return data;
}

function colorFromId(id, priority) {
  const palette = ["#8bd3dd", "#f6c177", "#a6e3a1", "#f38ba8", "#cba6f7"];
  return palette[Math.max(1, Math.min(5, Number(priority))) - 1] || "#8bd3dd";
}

function computeMaxTime(result) {
  return Math.max(1, ...result.balcoes.flatMap((row) => row.map((item) => Number(item.fim))));
}

function renderMetrics(result) {
  el("esperaMedia").textContent = `${fmt(result.espera_media)} min`;
  el("fifoMedia").textContent = `${fmt(result.fifo.espera_media)} min`;
  el("prioridadeMedia").textContent = `${fmt(result.prioridade.espera_media)} min`;
  el("melhoria").textContent = `${fmt((result.comparacao.melhoria_espera_media || 0) * 100)}%`;
  el("tempoExecucao").textContent = `${fmt(result.tempo_execucao_ms, 3)} ms`;
  el("nosExplorados").textContent = result.nos_explorados.toLocaleString("pt-PT");
  el("forcaBruta").textContent = result.forca_bruta_combinacoes.toLocaleString("pt-PT");
  el("podas").textContent = `${result.podas_custo.toLocaleString("pt-PT")} / ${result.podas_sla.toLocaleString("pt-PT")}`;
  el("eficiencia").textContent = `${fmt((result.eficiencia.reducoes || 0) * 100, 4)}%`;
}

function renderGantt(result) {
  const gantt = el("gantt");
  gantt.innerHTML = "";
  const maxTime = computeMaxTime(result);
  const totalWidth = Math.max(760, Math.round(maxTime * 24));
  const scale = (t) => (Number(t) / maxTime) * totalWidth;

  result.balcoes.forEach((items, index) => {
    const row = document.createElement("div");
    row.className = "gantt-row";

    const name = document.createElement("div");
    name.className = "b-name";
    name.textContent = `Balcao ${index + 1}`;

    const timeline = document.createElement("div");
    timeline.className = "timeline";
    timeline.style.width = `${totalWidth}px`;

    for (let tick = 0; tick <= 6; tick++) {
      const marker = document.createElement("div");
      marker.className = "tick";
      marker.style.left = `${(tick / 6) * totalWidth}px`;
      marker.dataset.label = `${fmt((tick / 6) * maxTime, 0)}m`;
      timeline.appendChild(marker);
    }

    items.forEach((job) => {
      const block = document.createElement("div");
      block.className = "block";
      block.style.left = `${scale(job.inicio)}px`;
      block.style.width = `${Math.max(36, scale(job.fim) - scale(job.inicio))}px`;
      block.style.background = colorFromId(job.cliente_id, job.prioridade);
      block.innerHTML = `<strong>${job.cliente_id}</strong><span>P${job.prioridade}</span>`;
      block.title = `${job.cliente_id}\nChegada: ${job.chegada} min\nInicio: ${job.inicio} min\nFim: ${job.fim} min\nEspera: ${job.espera} min`;
      timeline.appendChild(block);
    });

    row.appendChild(name);
    row.appendChild(timeline);
    gantt.appendChild(row);
  });
}

function renderOrder(result) {
  const wrap = el("ordemPorBalcoes");
  wrap.innerHTML = "";
  result.balcoes.forEach((items, index) => {
    const div = document.createElement("div");
    div.className = "order-item";
    const ids = items.map((item) => item.cliente_id).join(" -> ") || "-";
    div.innerHTML = `<span>Balcao ${index + 1}</span><strong>${ids}</strong>`;
    wrap.appendChild(div);
  });
}

function renderWaitTable(result) {
  const wrap = el("esperaClientes");
  wrap.innerHTML = "";
  result.clientes.forEach((client) => {
    const row = document.createElement("div");
    row.className = "table-row";
    row.innerHTML = `
      <strong>${client.id}</strong>
      <span>${client.balcao}</span>
      <span>Espera: ${fmt(client.espera_min)} min</span>
      <span class="${client.sla_ok ? "ok" : "bad"}">${client.sla_ok ? "SLA ok" : "SLA violado"}</span>
    `;
    wrap.appendChild(row);
  });
}

function renderResult(result) {
  renderMetrics(result);
  renderGantt(result);
  renderOrder(result);
  renderWaitTable(result);
  setStatus("Solucao otima calculada.", "ok");
}

async function loadDefault() {
  const res = await fetch("/api/resultado");
  const result = await res.json();
  clients = result.scenario.clients;
  el("numBalcoes").value = result.num_balcoes;
  renderClientEditor();
  renderResult(result);
}

async function handleOptimize() {
  try {
    const result = await optimize();
    renderResult(result);
  } catch (error) {
    setStatus(error.message || String(error), "bad");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  clients = exampleClients();
  renderClientEditor();

  el("btnAdd").addEventListener("click", () => {
    clients.push({
      id: `C${clients.length + 1}`,
      arrival_time: 0,
      service_time: 10,
      priority: 3,
      sla_deadline: 20,
    });
    renderClientEditor();
  });
  el("btnReset").addEventListener("click", loadDefault);
  el("btnOtimizar").addEventListener("click", handleOptimize);
  el("btnOtimizarTop").addEventListener("click", handleOptimize);
  loadDefault().catch((error) => setStatus(error.message || String(error), "bad"));
});
