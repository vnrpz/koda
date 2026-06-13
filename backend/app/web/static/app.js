"use strict";

const API = "";
let token = localStorage.getItem("koda_token") || "";
let companies = [];
let companyId = null;
let accountsCache = [];

const DOC_TYPES = {
  invoice: "Рахунок на оплату",
  sales_delivery: "Видаткова накладна",
  service_act: "Акт виконаних робіт",
  purchase: "Прибуткова накладна",
  bank_in: "Надходження на рахунок",
  bank_out: "Списання з рахунку",
  cash_in: "Прибутковий касовий ордер",
  cash_out: "Видатковий касовий ордер",
  tax_invoice: "Податкова накладна",
};
const VAT = { vat20: "ПДВ 20%", vat14: "ПДВ 14%", vat7: "ПДВ 7%", vat0: "ПДВ 0%", none: "Без ПДВ" };

// --------------------------------------------------------------------------- //
// API helper
// --------------------------------------------------------------------------- //
async function api(path, opts = {}) {
  const headers = opts.headers || {};
  if (token) headers["Authorization"] = "Bearer " + token;
  if (opts.body && !(opts.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(API + path, { ...opts, headers });
  if (res.status === 401) { logout(); throw new Error("Не авторизовано"); }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (e) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

const fmt = (n) => Number(n || 0).toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// --------------------------------------------------------------------------- //
// Auth
// --------------------------------------------------------------------------- //
document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const body = new FormData();
  body.append("username", document.getElementById("email").value);
  body.append("password", document.getElementById("password").value);
  try {
    const res = await fetch(API + "/api/auth/token", { method: "POST", body });
    if (!res.ok) throw new Error("Невірний email або пароль");
    const data = await res.json();
    token = data.access_token;
    localStorage.setItem("koda_token", token);
    await boot();
  } catch (err) {
    document.getElementById("login-error").textContent = err.message;
  }
});

function logout() {
  token = "";
  localStorage.removeItem("koda_token");
  document.getElementById("app").classList.add("hidden");
  document.getElementById("login").classList.remove("hidden");
}
document.getElementById("logout").addEventListener("click", logout);

// --------------------------------------------------------------------------- //
// Boot
// --------------------------------------------------------------------------- //
async function boot() {
  try { await api("/api/auth/me"); } catch (e) { logout(); return; }
  document.getElementById("login").classList.add("hidden");
  document.getElementById("app").classList.remove("hidden");
  document.getElementById("ver").textContent =
    document.getElementById("version-data").dataset.version;

  companies = await api("/api/companies");
  const sel = document.getElementById("company-select");
  sel.innerHTML = companies.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("");
  companyId = companies.length ? companies[0].id : null;
  sel.onchange = () => { companyId = Number(sel.value); render(currentView); };

  accountsCache = await api("/api/accounts");

  document.querySelectorAll(".sidebar nav a").forEach((a) => {
    a.onclick = () => {
      document.querySelectorAll(".sidebar nav a").forEach((x) => x.classList.remove("active"));
      a.classList.add("active");
      render(a.dataset.view);
    };
  });
  render("dashboard");
}

let currentView = "dashboard";
function render(view) {
  currentView = view;
  const c = document.getElementById("content");
  ({
    dashboard: viewDashboard,
    documents: viewDocuments,
    counterparties: viewCounterparties,
    nomenclature: viewNomenclature,
    accounts: viewAccounts,
    osv: viewOSV,
    balance: viewBalance,
    journal: viewJournal,
  }[view] || viewDashboard)(c);
}

const today = () => new Date().toISOString().slice(0, 10);
const yearStart = () => new Date().getFullYear() + "-01-01";

// --------------------------------------------------------------------------- //
// Dashboard
// --------------------------------------------------------------------------- //
async function viewDashboard(c) {
  c.innerHTML = `<h1>Огляд</h1><p class="sub">Зведення по організації</p><div id="dash"></div>`;
  const bal = await api(`/api/reports/balance-sheet?company_id=${companyId}&on_date=${today()}`);
  const osv = await api(`/api/reports/turnover-balance?company_id=${companyId}&date_from=${yearStart()}&date_to=${today()}`);
  const find = (code) => osv.find((r) => r.code === code) || {};
  const cash = (find("311").closing_debit || 0);
  const income = osv.filter((r) => r.code.startsWith("70")).reduce((s, r) => s + Number(r.turnover_credit), 0);
  document.getElementById("dash").innerHTML = `
    <div class="cards">
      <div class="card"><div class="label">Активи</div><div class="value">${fmt(bal.assets.total)}</div></div>
      <div class="card"><div class="label">Пасиви</div><div class="value">${fmt(bal.liabilities.total)}</div></div>
      <div class="card"><div class="label">Кошти на рахунку 311</div><div class="value green">${fmt(cash)}</div></div>
      <div class="card"><div class="label">Дохід від реалізації</div><div class="value green">${fmt(income)}</div></div>
      <div class="card"><div class="label">Дебіторка (361)</div><div class="value">${fmt(find("361").closing_debit)}</div></div>
      <div class="card"><div class="label">Кредиторка (631)</div><div class="value">${fmt(find("631").closing_credit)}</div></div>
      <div class="card"><div class="label">ПДВ (6412)</div><div class="value">${fmt((find("6412").closing_credit||0)-(find("6412").closing_debit||0))}</div></div>
      <div class="card"><div class="label">Баланс зведено</div><div class="value ${bal.balanced?'green':''}">${bal.balanced ? "Так ✓" : "Ні"}</div></div>
    </div>`;
}

// --------------------------------------------------------------------------- //
// Documents
// --------------------------------------------------------------------------- //
async function viewDocuments(c) {
  c.innerHTML = `<h1>Документи</h1><p class="sub">Первинні документи та проводки</p>
    <div class="toolbar">
      <button id="new-doc">+ Створити документ</button>
    </div><div id="docs"></div>`;
  document.getElementById("new-doc").onclick = () => openDocModal();
  await loadDocs();
}

async function loadDocs() {
  const docs = await api(`/api/documents?company_id=${companyId}`);
  document.getElementById("docs").innerHTML = `
    <table><thead><tr>
      <th>Дата</th><th>Тип</th><th>Номер</th><th>Контрагент</th>
      <th class="num">Сума</th><th class="num">ПДВ</th><th>Статус</th><th></th>
    </tr></thead><tbody>
    ${docs.map((d) => {
      const cp = "—";
      return `<tr>
        <td>${d.date}</td><td>${DOC_TYPES[d.type] || d.type}</td><td>${esc(d.number)}</td>
        <td>${cpName(d.counterparty_id)}</td>
        <td class="num">${fmt(d.amount)}</td><td class="num">${fmt(d.vat_amount)}</td>
        <td><span class="badge ${d.posted ? "posted" : "draft"}">${d.posted ? "Проведено" : "Чернетка"}</span></td>
        <td class="num">
          ${d.posted
            ? `<button class="btn-sm btn-secondary" onclick="unpostDoc(${d.id})">Розпровести</button>`
            : `<button class="btn-sm" onclick="postDoc(${d.id})">Провести</button>`}
          <button class="btn-sm btn-secondary" onclick="showEntries(${d.id})">Проводки</button>
        </td></tr>`;
    }).join("")}
    </tbody></table>`;
}
let cpCache = [];
function cpName(id) { const c = cpCache.find((x) => x.id === id); return c ? esc(c.name) : "—"; }

async function postDoc(id) { try { await api(`/api/documents/${id}/post`, { method: "POST" }); await loadDocs(); } catch (e) { alert(e.message); } }
async function unpostDoc(id) { await api(`/api/documents/${id}/unpost`, { method: "POST" }); await loadDocs(); }
async function showEntries(id) {
  const d = await api(`/api/documents/${id}`);
  const rows = d.entries.map((e) => `<tr><td>${e.date}</td><td>${e.debit_code}</td><td>${e.credit_code}</td><td class="num">${fmt(e.amount)}</td><td>${esc(e.content)}</td></tr>`).join("");
  openModal(`Проводки документа №${esc(d.number)}`, `
    <table><thead><tr><th>Дата</th><th>Дт</th><th>Кт</th><th class="num">Сума</th><th>Зміст</th></tr></thead>
    <tbody>${rows || '<tr><td colspan="5">Документ не проведено або без проводок</td></tr>'}</tbody></table>`);
}

async function openDocModal() {
  cpCache = await api("/api/counterparties");
  const noms = await api("/api/nomenclature");
  const banks = []; // спрощено: банк/каса беруться за замовчуванням на сервері
  let lines = [{ nomenclature_id: noms[0]?.id || null, quantity: 1, price: noms[0]?.price || 0, vat_rate: noms[0]?.vat_rate || "vat20" }];

  function lineRow(ln, i) {
    return `<tr>
      <td><select data-i="${i}" class="ln-nom">${noms.map((n) => `<option value="${n.id}" ${n.id==ln.nomenclature_id?"selected":""}>${esc(n.name)}</option>`).join("")}</select></td>
      <td><input data-i="${i}" class="ln-qty" type="number" step="0.001" value="${ln.quantity}" style="width:80px"></td>
      <td><input data-i="${i}" class="ln-price" type="number" step="0.01" value="${ln.price}" style="width:100px"></td>
      <td><select data-i="${i}" class="ln-vat">${Object.entries(VAT).map(([k,v])=>`<option value="${k}" ${k==ln.vat_rate?"selected":""}>${v}</option>`).join("")}</select></td>
      <td class="num">${fmt(ln.quantity*ln.price)}</td>
    </tr>`;
  }
  const body = `
    <div class="form-grid">
      <label>Тип документа<select id="d-type">${Object.entries(DOC_TYPES).map(([k,v])=>`<option value="${k}">${v}</option>`).join("")}</select></label>
      <label>Дата<input id="d-date" type="date" value="${today()}"></label>
      <label>Номер<input id="d-number" placeholder="авто"></label>
      <label>Контрагент<select id="d-cp"><option value="">—</option>${cpCache.map((c)=>`<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>
      <label class="full">Сума (для банк/каса)<input id="d-amount" type="number" step="0.01" value="0"></label>
    </div>
    <h3 style="margin-top:18px">Рядки (для товарних документів)</h3>
    <table id="lines-tbl"><thead><tr><th>Номенклатура</th><th>К-сть</th><th>Ціна</th><th>ПДВ</th><th class="num">Сума</th></tr></thead>
    <tbody id="lines-body">${lines.map(lineRow).join("")}</tbody></table>
    <button type="button" class="btn-sm btn-secondary" id="add-line" style="margin-top:8px">+ Рядок</button>`;

  openModal("Новий документ", body, async () => {
    const payload = {
      type: document.getElementById("d-type").value,
      number: document.getElementById("d-number").value,
      date: document.getElementById("d-date").value,
      company_id: companyId,
      counterparty_id: Number(document.getElementById("d-cp").value) || null,
      amount: Number(document.getElementById("d-amount").value) || 0,
      lines: lines.map((l) => ({ nomenclature_id: l.nomenclature_id, quantity: l.quantity, price: l.price, vat_rate: l.vat_rate })),
    };
    const isMoney = ["bank_in","bank_out","cash_in","cash_out"].includes(payload.type);
    if (isMoney) payload.lines = [];
    await api("/api/documents", { method: "POST", body: payload });
    closeModal();
    await loadDocs();
  });

  function syncLines() {
    document.querySelectorAll(".ln-qty").forEach((el) => lines[+el.dataset.i].quantity = Number(el.value));
    document.querySelectorAll(".ln-price").forEach((el) => lines[+el.dataset.i].price = Number(el.value));
    document.querySelectorAll(".ln-vat").forEach((el) => lines[+el.dataset.i].vat_rate = el.value);
    document.querySelectorAll(".ln-nom").forEach((el) => lines[+el.dataset.i].nomenclature_id = Number(el.value));
    document.getElementById("lines-body").innerHTML = lines.map(lineRow).join("");
    bindLines();
  }
  function bindLines() {
    document.querySelectorAll(".ln-qty,.ln-price,.ln-vat,.ln-nom").forEach((el) => el.onchange = syncLines);
  }
  bindLines();
  document.getElementById("add-line").onclick = () => {
    lines.push({ nomenclature_id: noms[0]?.id || null, quantity: 1, price: noms[0]?.price || 0, vat_rate: "vat20" });
    document.getElementById("lines-body").innerHTML = lines.map(lineRow).join("");
    bindLines();
  };
}

// --------------------------------------------------------------------------- //
// Counterparties
// --------------------------------------------------------------------------- //
async function viewCounterparties(c) {
  c.innerHTML = `<h1>Контрагенти</h1><p class="sub">Покупці, постачальники</p>
    <div class="toolbar"><button id="new-cp">+ Додати</button></div><div id="cp"></div>`;
  document.getElementById("new-cp").onclick = () => cpModal();
  await loadCP();
}
async function loadCP() {
  const list = await api("/api/counterparties");
  cpCache = list;
  document.getElementById("cp").innerHTML = `<table><thead><tr>
    <th>Назва</th><th>Тип</th><th>ЄДРПОУ/ІПН</th><th>Платник ПДВ</th><th>Телефон</th></tr></thead>
    <tbody>${list.map((x)=>`<tr><td>${esc(x.name)}</td><td>${x.type==="legal"?"Юр. особа":"Фіз. особа"}</td>
    <td>${esc(x.edrpou||x.ipn)}</td><td>${x.is_vat_payer?"Так":"Ні"}</td><td>${esc(x.phone)}</td></tr>`).join("")}</tbody></table>`;
}
function cpModal() {
  openModal("Новий контрагент", `<div class="form-grid">
    <label class="full">Назва<input id="cp-name"></label>
    <label>Тип<select id="cp-type"><option value="legal">Юр. особа</option><option value="individual">Фіз. особа / ФОП</option></select></label>
    <label>ЄДРПОУ<input id="cp-edrpou"></label>
    <label>ІПН<input id="cp-ipn"></label>
    <label>Платник ПДВ<select id="cp-vat"><option value="false">Ні</option><option value="true">Так</option></select></label>
    <label>Телефон<input id="cp-phone"></label>
    <label>IBAN<input id="cp-iban"></label>
    <label class="full">Адреса<input id="cp-address"></label>
  </div>`, async () => {
    await api("/api/counterparties", { method: "POST", body: {
      name: val("cp-name"), type: val("cp-type"), edrpou: val("cp-edrpou"), ipn: val("cp-ipn"),
      is_vat_payer: val("cp-vat") === "true", phone: val("cp-phone"),
      bank_account: val("cp-iban"), address: val("cp-address"),
    }});
    closeModal(); await loadCP();
  });
}

// --------------------------------------------------------------------------- //
// Nomenclature
// --------------------------------------------------------------------------- //
async function viewNomenclature(c) {
  c.innerHTML = `<h1>Номенклатура</h1><p class="sub">Товари та послуги</p>
    <div class="toolbar"><button id="new-nom">+ Додати</button></div><div id="nom"></div>`;
  document.getElementById("new-nom").onclick = () => nomModal();
  await loadNom();
}
async function loadNom() {
  const list = await api("/api/nomenclature");
  document.getElementById("nom").innerHTML = `<table><thead><tr>
    <th>Назва</th><th>Артикул</th><th>Тип</th><th>ПДВ</th><th class="num">Ціна</th><th class="num">Собівартість</th></tr></thead>
    <tbody>${list.map((x)=>`<tr><td>${esc(x.name)}</td><td>${esc(x.sku)}</td>
    <td>${x.type==="goods"?"Товар":"Послуга"}</td><td>${VAT[x.vat_rate]}</td>
    <td class="num">${fmt(x.price)}</td><td class="num">${fmt(x.cost)}</td></tr>`).join("")}</tbody></table>`;
}
function nomModal() {
  openModal("Нова позиція", `<div class="form-grid">
    <label class="full">Назва<input id="n-name"></label>
    <label>Артикул<input id="n-sku"></label>
    <label>Тип<select id="n-type"><option value="goods">Товар</option><option value="service">Послуга</option></select></label>
    <label>Ставка ПДВ<select id="n-vat">${Object.entries(VAT).map(([k,v])=>`<option value="${k}">${v}</option>`).join("")}</select></label>
    <label>Ціна (з ПДВ)<input id="n-price" type="number" step="0.01" value="0"></label>
    <label>Собівартість<input id="n-cost" type="number" step="0.01" value="0"></label>
    <label>УКТ ЗЕД<input id="n-uktzed"></label>
  </div>`, async () => {
    await api("/api/nomenclature", { method: "POST", body: {
      name: val("n-name"), sku: val("n-sku"), type: val("n-type"), vat_rate: val("n-vat"),
      price: Number(val("n-price")), cost: Number(val("n-cost")), uktzed: val("n-uktzed"),
    }});
    closeModal(); await loadNom();
  });
}

// --------------------------------------------------------------------------- //
// Accounts / reports
// --------------------------------------------------------------------------- //
function viewAccounts(c) {
  c.innerHTML = `<h1>План рахунків</h1><p class="sub">Наказ Мінфіну №291</p>
    <table><thead><tr><th>Код</th><th>Назва</th><th>Тип</th><th>Забаланс.</th></tr></thead>
    <tbody>${accountsCache.map((a)=>`<tr><td><b>${a.code}</b></td><td style="${a.is_group?'font-weight:600':''}">${esc(a.name)}</td>
    <td>${{active:"Активний",passive:"Пасивний",active_passive:"Актив.-пасив."}[a.kind]}</td>
    <td>${a.off_balance?"так":""}</td></tr>`).join("")}</tbody></table>`;
}

async function viewOSV(c) {
  c.innerHTML = `<h1>Оборотно-сальдова відомість</h1>
    <div class="toolbar">
      <input id="osv-from" type="date" value="${yearStart()}">
      <input id="osv-to" type="date" value="${today()}">
      <button id="osv-go">Сформувати</button>
    </div><div id="osv"></div>`;
  document.getElementById("osv-go").onclick = loadOSV;
  await loadOSV();
}
async function loadOSV() {
  const f = val("osv-from"), t = val("osv-to");
  const rows = await api(`/api/reports/turnover-balance?company_id=${companyId}&date_from=${f}&date_to=${t}`);
  const sum = (k) => rows.reduce((s, r) => s + Number(r[k]), 0);
  document.getElementById("osv").innerHTML = `<table><thead>
    <tr><th rowspan="2">Рахунок</th><th rowspan="2">Назва</th><th colspan="2">Сальдо на початок</th>
    <th colspan="2">Оборот</th><th colspan="2">Сальдо на кінець</th></tr>
    <tr><th class="num">Дт</th><th class="num">Кт</th><th class="num">Дт</th><th class="num">Кт</th><th class="num">Дт</th><th class="num">Кт</th></tr></thead>
    <tbody>${rows.map((r)=>`<tr><td><b>${r.code}</b></td><td>${esc(r.name)}</td>
      <td class="num">${z(r.opening_debit)}</td><td class="num">${z(r.opening_credit)}</td>
      <td class="num">${z(r.turnover_debit)}</td><td class="num">${z(r.turnover_credit)}</td>
      <td class="num">${z(r.closing_debit)}</td><td class="num">${z(r.closing_credit)}</td></tr>`).join("")}</tbody>
    <tfoot class="tfoot"><tr><td colspan="2">Разом</td>
      <td class="num">${fmt(sum("opening_debit"))}</td><td class="num">${fmt(sum("opening_credit"))}</td>
      <td class="num">${fmt(sum("turnover_debit"))}</td><td class="num">${fmt(sum("turnover_credit"))}</td>
      <td class="num">${fmt(sum("closing_debit"))}</td><td class="num">${fmt(sum("closing_credit"))}</td></tr></tfoot>
    </table>`;
}
const z = (n) => Number(n) ? fmt(n) : "";

async function viewBalance(c) {
  c.innerHTML = `<h1>Баланс</h1><div class="toolbar"><input id="bal-date" type="date" value="${today()}"><button id="bal-go">Сформувати</button></div><div id="bal"></div>`;
  document.getElementById("bal-go").onclick = loadBalance;
  await loadBalance();
}
async function loadBalance() {
  const b = await api(`/api/reports/balance-sheet?company_id=${companyId}&on_date=${val("bal-date")}`);
  document.getElementById("bal").innerHTML = `<div style="display:grid;grid-template-columns:1fr 1fr;gap:24px">
    <div><h3>Актив</h3><table>
      <tr><td>Необоротні активи</td><td class="num">${fmt(b.assets.fixed_assets)}</td></tr>
      <tr><td>Запаси</td><td class="num">${fmt(b.assets.inventory)}</td></tr>
      <tr><td>Дебіторська заборгованість</td><td class="num">${fmt(b.assets.receivables)}</td></tr>
      <tr><td>Грошові кошти</td><td class="num">${fmt(b.assets.cash)}</td></tr>
      <tr><td>Інші активи</td><td class="num">${fmt(b.assets.other)}</td></tr>
      <tr class="tfoot"><td>Баланс</td><td class="num">${fmt(b.assets.total)}</td></tr></table></div>
    <div><h3>Пасив</h3><table>
      <tr><td>Власний капітал</td><td class="num">${fmt(b.liabilities.equity)}</td></tr>
      <tr><td>Довгострокові зобов'язання</td><td class="num">${fmt(b.liabilities.long_term)}</td></tr>
      <tr><td>Поточні зобов'язання</td><td class="num">${fmt(b.liabilities.short_term)}</td></tr>
      <tr class="tfoot"><td>Баланс</td><td class="num">${fmt(b.liabilities.total)}</td></tr></table></div>
  </div><p class="sub" style="margin-top:16px">Баланс зведено: ${b.balanced ? "✓ так" : "✗ ні"}</p>`;
}

async function viewJournal(c) {
  c.innerHTML = `<h1>Журнал проводок</h1><div class="toolbar">
    <input id="j-from" type="date" value="${yearStart()}"><input id="j-to" type="date" value="${today()}">
    <button id="j-go">Показати</button></div><div id="j"></div>`;
  document.getElementById("j-go").onclick = loadJournal;
  await loadJournal();
}
async function loadJournal() {
  const rows = await api(`/api/reports/journal?company_id=${companyId}&date_from=${val("j-from")}&date_to=${val("j-to")}`);
  document.getElementById("j").innerHTML = `<table><thead><tr><th>Дата</th><th>Дт</th><th>Кт</th><th class="num">Сума</th><th>Зміст</th></tr></thead>
    <tbody>${rows.map((e)=>`<tr><td>${e.date}</td><td>${e.debit_code}</td><td>${e.credit_code}</td><td class="num">${fmt(e.amount)}</td><td>${esc(e.content)}</td></tr>`).join("")}</tbody></table>`;
}

// --------------------------------------------------------------------------- //
// Modal helpers
// --------------------------------------------------------------------------- //
function openModal(title, bodyHtml, onSave) {
  const back = document.createElement("div");
  back.className = "modal-back";
  back.innerHTML = `<div class="modal"><h2>${esc(title)}</h2><div class="modal-body">${bodyHtml}</div>
    <div class="modal-actions">
      <button class="btn-secondary" id="m-cancel">Закрити</button>
      ${onSave ? '<button id="m-save">Зберегти</button>' : ""}
    </div></div>`;
  document.body.appendChild(back);
  document.getElementById("m-cancel").onclick = closeModal;
  if (onSave) document.getElementById("m-save").onclick = async () => { try { await onSave(); } catch (e) { alert(e.message); } };
  back.onclick = (e) => { if (e.target === back) closeModal(); };
}
function closeModal() { document.querySelector(".modal-back")?.remove(); }
const val = (id) => document.getElementById(id).value;

// expose handlers used in inline onclick
window.postDoc = postDoc;
window.unpostDoc = unpostDoc;
window.showEntries = showEntries;

// auto-login if token present
if (token) boot();
