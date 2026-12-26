(() => {
  "use strict";

  const NAV_ITEMS = [
    ["Ranked accounts", "▤"],
    ["Rings", "◎"],
    ["Money trail", "↗"],
    ["Account search", "⌕"],
    ["3D view", "◇"],
    ["New payment", "+"],
    ["Test accounts", "✓", "use_test_accounts"],
    ["Manage logins", "♙", "manage_users"],
    ["Data source", "▱", "change_folder"],
    ["My account", "○"]
  ];
  const SHAPES = [
    "One pays the next",
    "Money returns to the first account",
    "Many pay one, who passes it on"
  ];
  const app = document.getElementById("app");
  const navigation = document.getElementById("navigation");
  const content = document.getElementById("content");
  const notice = document.getElementById("notice");
  const userContext = document.getElementById("user-context");
  const logoutButton = document.getElementById("logout");
  const themeButton = document.getElementById("theme-toggle");
  const state = {
    session: null,
    page: "Ranked accounts",
    loading: false,
    pendingPlan: null,
    users: [],
    scenes: [],
    selectedScene: 0
  };

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = String(text);
    if (className) node.className = className;
    return node;
  }

  function setChildren(parent, children) {
    parent.replaceChildren(...children.filter(Boolean));
    return parent;
  }

  function button(label, className, action, type) {
    const node = element("button", label, `button ${className || ""}`.trim());
    node.type = type || "button";
    if (action) node.addEventListener("click", action);
    return node;
  }

  function heading(title, intro) {
    const wrap = document.createDocumentFragment();
    wrap.append(element("h1", title, "page-heading"));
    if (intro) wrap.append(element("p", intro, "page-intro"));
    return wrap;
  }

  function panel(title, contentNode) {
    const box = element("section", null, "panel");
    box.setAttribute("aria-label", title);
    box.append(element("h2", title));
    if (contentNode) box.append(contentNode);
    return box;
  }

  function labelInput(labelText, name, options) {
    const opts = options || {};
    const wrap = element("label", null, "field");
    const label = element("span", labelText);
    const input = document.createElement(opts.multiline ? "textarea" : (opts.type === "select" ? "select" : "input"));
    input.name = name;
    if (opts.type && opts.type !== "select") input.type = opts.type;
    if (opts.required) input.required = true;
    if (opts.min !== undefined) input.min = String(opts.min);
    if (opts.max !== undefined) input.max = String(opts.max);
    if (opts.step !== undefined) input.step = String(opts.step);
    if (opts.placeholder) input.placeholder = opts.placeholder;
    if (opts.value !== undefined) input.value = String(opts.value);
    if (opts.rows) input.rows = opts.rows;
    if (opts.autocomplete) input.autocomplete = opts.autocomplete;
    if (opts.options) {
      for (const choice of opts.options) {
        const option = element("option", choice.label);
        option.value = choice.value;
        input.append(option);
      }
      if (opts.selected !== undefined) input.value = opts.selected;
    }
    wrap.append(label, input);
    if (opts.help) wrap.append(element("small", opts.help));
    return { wrap, input };
  }

  function checkInput(labelText, name, checked) {
    const wrap = element("label", null, "check-row");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.name = name;
    input.checked = Boolean(checked);
    wrap.append(input, element("span", labelText));
    return { wrap, input };
  }

  function form(fields, submitText, handler, submitClass) {
    const formNode = document.createElement("form");
    const grid = element("div", null, "field-grid");
    for (const field of fields) grid.append(field.wrap);
    formNode.append(grid);
    const actions = element("div", null, "form-actions");
    const submit = button(submitText, submitClass || "", null, "submit");
    actions.append(submit);
    formNode.append(actions);
    formNode.addEventListener("submit", async event => {
      event.preventDefault();
      submit.disabled = true;
      try {
        await handler(new FormData(formNode), formNode);
      } catch (error) {
        showNotice(errorMessage(error), "error");
      } finally {
        submit.disabled = false;
      }
    });
    return formNode;
  }

  function fieldValue(data, name) {
    const value = data.get(name);
    return value === null ? "" : String(value).trim();
  }

  function showNotice(message, kind) {
    notice.textContent = message || "";
    notice.dataset.kind = kind || "info";
    notice.hidden = !message;
  }

  function clearNotice() {
    showNotice("", "info");
  }

  function setLoading(isLoading, message) {
    state.loading = isLoading;
    content.setAttribute("aria-busy", String(isLoading));
    if (isLoading) {
      const loading = element("div", null, "loading");
      loading.append(element("span", null, "spinner"), element("span", message || "Loading…"));
      content.replaceChildren(loading);
    }
  }

  function errorMessage(error) {
    if (error && error.message) return error.message;
    return "Something went wrong. Please try again.";
  }

  async function api(path, options) {
    const opts = options || {};
    const method = (opts.method || "GET").toUpperCase();
    const headers = new Headers(opts.headers || {});
    const init = { method, credentials: "same-origin", headers };
    if (opts.body !== undefined) {
      headers.set("Content-Type", "application/json");
      init.body = JSON.stringify(opts.body);
    }
    if (["POST", "PATCH", "DELETE"].includes(method)) headers.set("X-Khoj-Request", "1");
    let response;
    try {
      response = await fetch(path, init);
    } catch (_) {
      throw new Error("Could not reach Khoj. Check your connection and try again.");
    }
    const raw = await response.text();
    let data = null;
    if (raw) {
      try { data = JSON.parse(raw); }
      catch (_) { data = { message: raw }; }
    }
    if (!response.ok) {
      const detail = data && (data.detail || data.message || data.error);
      if (response.status === 401 && state.session && state.session.authenticated) {
        state.session = null;
        renderAuth();
      }
      throw new Error(typeof detail === "string" ? detail : `Request failed (${response.status}).`);
    }
    return data || {};
  }

  function requestPage(name) {
    state.page = name;
    state.pendingPlan = null;
    clearNotice();
    renderNavigation();
    loadPage(name);
  }

  function can(permission) {
    return Boolean(state.session && state.session.user && state.session.user.permissions &&
      state.session.user.permissions[permission]);
  }

  function allowedPages() {
    return NAV_ITEMS.filter(item => !item[2] || can(item[2])).map(item => item[0]);
  }

  function renderNavigation() {
    const visible = state.session && state.session.authenticated
      ? NAV_ITEMS.filter(item => !item[2] || can(item[2]))
      : [];
    navigation.replaceChildren(...visible.map(([name, icon]) => {
      const link = element("a", null, "nav-link");
      link.href = "#";
      link.setAttribute("data-page", name);
      if (name === state.page) link.setAttribute("aria-current", "page");
      const mark = element("span", icon, "nav-mark");
      mark.setAttribute("aria-hidden", "true");
      link.append(mark, element("span", name));
      link.addEventListener("click", event => {
        event.preventDefault();
        requestPage(name);
      });
      return link;
    }));
    logoutButton.hidden = !(state.session && state.session.authenticated);
    userContext.textContent = state.session && state.session.authenticated
      ? `${state.session.user.name} · ${state.session.user.role}${state.session.user.access ? ` · ${state.session.user.access}` : ""}`
      : "Finds money loops, mule accounts and linked groups";
  }

  function renderAuth() {
    state.session = state.session || { authenticated: false, needs_setup: false };
    app.classList.add("auth-mode");
    renderNavigation();
    navigation.replaceChildren();
    const setup = Boolean(state.session.needs_setup);
    const card = element("section", null, "card auth-card");
    const logo = document.createElement("img");
    logo.src = "logo_with_name.svg";
    logo.alt = "Khoj";
    logo.className = "auth-logo";
    card.append(logo);
    card.append(element("h1", setup ? "Create the first admin" : "Welcome back", "auth-title"));
    card.append(element("p",
      setup ? "Set up the first administrator to begin. Keep your setup code private."
        : "Sign in to review payment activity and account risk.",
      "auth-subtitle"));
    if (setup) {
      const setupCode = labelInput("Setup code", "setup_code", {
        type: "password", autocomplete: "one-time-code",
        help: "Enter the setup code provided by the dashboard owner."
      });
      const name = labelInput("User name", "name", { required: true, autocomplete: "username" });
      const password = labelInput("Password", "password", { type: "password", required: true, autocomplete: "new-password" });
      const repeated = labelInput("Repeat password", "repeat_password", { type: "password", required: true, autocomplete: "new-password" });
      const fields = [setupCode, name, password, repeated];
      card.append(form(fields, "Create admin", async data => {
        const pass = fieldValue(data, "password");
        if (pass !== fieldValue(data, "repeat_password")) throw new Error("The passwords do not match.");
        await api("/api/auth/setup", { method: "POST", body: {
          setup_code: fieldValue(data, "setup_code"),
          name: fieldValue(data, "name"),
          password: pass
        } });
        await refreshSession();
        showNotice("Admin account created.", "success");
      }));
    } else {
      const name = labelInput("User name", "name", { required: true, autocomplete: "username" });
      const password = labelInput("Password", "password", { type: "password", required: true, autocomplete: "current-password" });
      card.append(form([name, password], "Sign in", async data => {
        await api("/api/auth/login", { method: "POST", body: {
          name: fieldValue(data, "name"),
          password: fieldValue(data, "password")
        } });
        await refreshSession();
      }));
    }
    content.className = "content auth-wrap";
    content.replaceChildren(card);
    content.setAttribute("aria-busy", "false");
    logoutButton.hidden = true;
  }

  async function refreshSession() {
    setLoading(true, "Checking your session…");
    try {
      state.session = await api("/api/session");
      if (state.session.authenticated) {
        app.classList.remove("auth-mode");
        content.className = "content";
        const pages = allowedPages();
        if (!pages.includes(state.page)) state.page = "Ranked accounts";
        renderNavigation();
        await loadPage(state.page);
      } else {
        renderAuth();
      }
    } catch (error) {
      renderAuth();
      showNotice(errorMessage(error), "error");
    }
  }

  function addTitle(title, intro) {
    content.replaceChildren(heading(title, intro));
  }

  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function valueText(value) {
    if (value === null || value === undefined) return "—";
    if (typeof value === "object") {
      try { return JSON.stringify(value); } catch (_) { return String(value); }
    }
    return String(value);
  }

  function dataTable(rows, options) {
    const opts = options || {};
    const tableWrap = element("div", null, "data-table-wrap");
    const table = document.createElement("table");
    const allRows = asArray(rows);
    let columns = opts.columns || [];
    if (!columns.length && allRows.length) {
      const keys = new Set();
      for (const row of allRows) {
        if (row && typeof row === "object" && !Array.isArray(row)) {
          Object.keys(row).forEach(key => keys.add(key));
        }
      }
      columns = Array.from(keys);
    }
    if (!columns.length) return element("div", opts.empty || "No results to show.", "empty-state");
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");
    for (const column of columns) headerRow.append(element("th", column));
    if (opts.action) headerRow.append(element("th", "Action"));
    head.append(headerRow);
    const body = document.createElement("tbody");
    for (const row of allRows) {
      const tr = document.createElement("tr");
      for (const column of columns) {
        const cell = document.createElement("td");
        const value = row && typeof row === "object" ? row[column] : row;
        if (opts.linkColumn === column && value !== null && value !== undefined) {
          const link = element("button", valueText(value), "table-action");
          link.type = "button";
          link.addEventListener("click", () => {
            Promise.resolve(opts.onSelect(value)).catch(error => showNotice(errorMessage(error), "error"));
          });
          cell.append(link);
        } else {
          cell.textContent = valueText(value);
        }
        tr.append(cell);
      }
      if (opts.action) {
        const cell = document.createElement("td");
        cell.append(opts.action(row));
        tr.append(cell);
      }
      body.append(tr);
    }
    table.append(head, body);
    tableWrap.append(table);
    return tableWrap;
  }

  function valueTree(value) {
    const list = element("ul", null, "result-tree");
    if (value === null || value === undefined) {
      list.append(element("li", "No data returned.", "empty-state"));
      return list;
    }
    if (Array.isArray(value)) {
      if (!value.length) list.append(element("li", "No items.", "empty-state"));
      value.forEach((item, index) => list.append(treeEntry(String(index + 1), item)));
    } else if (typeof value === "object") {
      const entries = Object.entries(value);
      if (!entries.length) list.append(element("li", "No details available.", "empty-state"));
      entries.forEach(([key, item]) => list.append(treeEntry(key, item)));
    } else {
      list.append(treeEntry("Value", value));
    }
    return list;
  }

  function treeEntry(key, value) {
    const li = document.createElement("li");
    const details = document.createElement("details");
    const summary = element("summary", key);
    details.append(summary);
    if (value && typeof value === "object") {
      const nested = valueTree(value);
      nested.classList.add("tree-value");
      details.append(nested);
    } else {
      details.append(element("div", valueText(value), "tree-value"));
    }
    li.append(details);
    return li;
  }

  function renderFlags(flags) {
    const list = element("ul", null, "flag-list");
    const items = asArray(flags);
    if (!items.length) {
      list.append(element("li", "No flags were reported for this account.", "empty-state"));
      return list;
    }
    items.forEach(flag => {
      const li = element("li", null, "flag-item");
      const signal = flag && flag.signal !== undefined ? flag.signal : "Signal";
      li.append(element("strong", valueText(signal)));
      if (flag && flag.reason !== undefined) li.append(element("p", valueText(flag.reason)));
      if (flag && flag.since !== undefined && flag.since !== null) {
        li.append(element("p", `Since: ${valueText(flag.since)}`));
      }
      list.append(li);
    });
    return list;
  }

  function renderMetrics(summary) {
    const grid = element("div", null, "cards-grid");
    for (const [key, value] of Object.entries(summary || {})) {
      const metric = element("div", null, "metric");
      metric.append(element("span", key.replaceAll("_", " "), "metric-label"));
      metric.append(element("strong", valueText(value), "metric-value"));
      grid.append(metric);
    }
    if (!grid.childElementCount) grid.append(element("div", "No summary data available.", "empty-state"));
    return grid;
  }

  function renderRankings(rankings) {
    const table = dataTable(asArray(rankings).map(item => ({
      account_id: item.account_id,
      score: item.score,
      level: item.level,
      flags: asArray(item.flags).map(flag => flag.signal).filter(Boolean).join(", ") || "No flags"
    })), {
      columns: ["account_id", "score", "level", "flags"],
      linkColumn: "account_id",
      onSelect: id => showAccount(String(id)),
      empty: "No ranked accounts were returned."
    });
    return table;
  }

  async function loadOverview() {
    const data = await api("/api/overview");
    addTitle("Ranked accounts", "A concise overview of transaction activity and accounts that need a closer look.");
    content.append(panel("At a glance", renderMetrics(data.summary)));
    const section = panel("Highest-risk accounts", renderRankings(data.rankings));
    section.classList.add("spaced-top");
    content.append(section);
    if (asArray(data.rankings).length) {
      const flagsWrap = element("div");
      asArray(data.rankings).slice(0, 5).forEach(item => {
        const block = element("section", null, "spaced-top");
        const name = item && item.account_id !== undefined ? item.account_id : "Account";
        block.append(element("h3", `${valueText(name)} · ${valueText(item.level || "Risk")}`));
        block.append(renderFlags(item.flags));
        flagsWrap.append(block);
      });
      const detail = panel("Recent account signals", flagsWrap);
      detail.classList.add("spaced-top");
      content.append(detail);
    }
  }

  async function loadRings(kind) {
    const data = await api(`/api/rings?kind=${encodeURIComponent(kind)}`);
    addTitle("Rings", "Browse the descriptive details returned for loops, linked accounts, and funnels.");
    const selector = element("div", null, "form-actions");
    for (const [value, label] of [["loops", "Loops"], ["linked", "Linked accounts"], ["funnels", "Funnels"]]) {
      const tab = button(label, value === kind ? "" : "button-secondary", () => loadPage("Rings", { kind }));
      tab.setAttribute("aria-pressed", String(value === kind));
      selector.append(tab);
    }
    content.append(selector);
    const items = asArray(data.items);
    const list = element("div");
    if (!items.length) list.append(element("div", "No matching patterns were returned.", "empty-state"));
    items.forEach((item, index) => {
      const card = element("section", null, "panel spaced-top");
      const description = item && item.description !== undefined ? item.description : `${kind} ${index + 1}`;
      card.append(element("h2", valueText(description)));
      if (item && Object.prototype.hasOwnProperty.call(item, "data")) card.append(valueTree(item.data));
      else card.append(valueTree(item));
      list.append(card);
    });
    content.append(list);
  }

  function loadPage(name, params) {
    if (!state.session || !state.session.authenticated) return renderAuth();
    if (!allowedPages().includes(name)) {
      state.page = "Ranked accounts";
      return loadPage(state.page);
    }
    renderNavigation();
    setLoading(true);
    clearNotice();
    let task;
    switch (name) {
      case "Ranked accounts": task = loadOverview(); break;
      case "Rings": task = loadRings((params && params.kind) || "loops"); break;
      case "Money trail": task = renderTrail(); break;
      case "Account search": task = renderSearch(); break;
      case "3D view": task = renderScenes(); break;
      case "New payment": task = renderPayments(); break;
      case "Test accounts": task = renderTestAccounts(); break;
      case "Manage logins": task = renderUsers(); break;
      case "Data source": task = renderDataSource(); break;
      case "My account": task = renderMyAccount(); break;
      default: task = Promise.resolve();
    }
    Promise.resolve(task).catch(error => {
      if (!state.session || !state.session.authenticated) {
        renderAuth();
        showNotice(errorMessage(error), "error");
        return;
      }
      content.replaceChildren(heading(name, ""));
      content.append(element("div", errorMessage(error), "empty-state"));
      showNotice(errorMessage(error), "error");
    }).finally(() => {
      content.setAttribute("aria-busy", "false");
    });
  }

  async function showAccount(id) {
    const data = await api(`/api/accounts/${encodeURIComponent(id)}`);
    state.page = "Account search";
    renderNavigation();
    addTitle("Account details", `Details for ${id}.`);
    content.append(panel("Account and risk", valueTree({ account: data.account, risk: data.risk })));
    content.append(panel("Money in", dataTable(asArray(data.incoming), { empty: "No incoming payments returned." })));
    content.append(panel("Money out", dataTable(asArray(data.outgoing), { empty: "No outgoing payments returned." })));
    const back = button("Back to account search", "button-secondary", () => requestPage("Account search"));
    const actions = element("div", null, "form-actions spaced-top");
    actions.append(back);
    content.append(actions);
  }

  async function renderSearch() {
    addTitle("Account search", "Find accounts by bank and ID prefix. Select a result for its risk and payment details.");
    const bank = labelInput("Bank", "bank", { placeholder: "e.g. HBL" });
    const prefix = labelInput("Account ID starts with", "prefix", { placeholder: "Account prefix" });
    const searchForm = document.createElement("form");
    searchForm.className = "inline-form";
    searchForm.append(bank.wrap, prefix.wrap);
    const submit = button("Search", "", null, "submit");
    searchForm.append(submit);
    const results = element("div", null, "spaced-top");
    searchForm.addEventListener("submit", async event => {
      event.preventDefault();
      submit.disabled = true;
      results.replaceChildren(element("div", "Searching…", "loading"));
      try {
        const query = new URLSearchParams();
        if (bank.input.value.trim()) query.set("bank", bank.input.value.trim());
        if (prefix.input.value.trim()) query.set("prefix", prefix.input.value.trim());
        const data = await api(`/api/accounts?${query.toString()}`);
        const ids = asArray(data.items).map(account_id => ({ account_id }));
        results.replaceChildren(dataTable(ids, {
          columns: ["account_id"],
          linkColumn: "account_id",
          onSelect: id => showAccount(String(id)),
          empty: "No accounts matched that search."
        }));
      } catch (error) {
        results.replaceChildren(element("div", errorMessage(error), "empty-state"));
      } finally {
        submit.disabled = false;
      }
    });
    content.append(panel("Search accounts", searchForm));
    content.append(results);
  }

  async function renderTrail() {
    addTitle("Money trail", "Follow the money from an account and review each reached account and route.");
    const id = labelInput("Origin account ID", "id", { required: true, placeholder: "Account ID" });
    const hops = labelInput("Maximum hops", "hops", { type: "number", min: 1, max: 20, value: 2 });
    const since = labelInput("Follow from (optional)", "since", { type: "datetime-local" });
    const formNode = document.createElement("form");
    const grid = element("div", null, "field-grid three");
    grid.append(id.wrap, hops.wrap, since.wrap);
    formNode.append(grid);
    const submit = button("Trace money", "", null, "submit");
    const actions = element("div", null, "form-actions");
    actions.append(submit);
    formNode.append(actions);
    const result = element("div", null, "spaced-top");
    formNode.addEventListener("submit", async event => {
      event.preventDefault();
      submit.disabled = true;
      result.replaceChildren(element("div", "Tracing payments…", "loading"));
      try {
        const query = new URLSearchParams({ hops: hops.input.value || "2" });
        if (since.input.value) query.set("since", new Date(since.input.value).toISOString());
        const data = await api(`/api/trails/${encodeURIComponent(id.input.value.trim())}?${query}`);
        result.replaceChildren(
          panel("Origin account", valueTree(data.origin)),
          panel("Accounts reached", dataTable(asArray(data.reached), { empty: "No accounts were reached." })),
          panel("Returned to origin", valueTree(data.returned))
        );
      } catch (error) {
        result.replaceChildren(element("div", errorMessage(error), "empty-state"));
      } finally {
        submit.disabled = false;
      }
    });
    content.append(panel("Trace settings", formNode), result);
  }

  async function renderScenes() {
    addTitle("3D view", "Explore the animated tour of the current analysis. Use the controls inside the scene to navigate.");
    const scenePanel = element("section", null, "panel");
    scenePanel.append(element("h2", "Analysis tour"));
    const frame = document.createElement("iframe");
    frame.src = "/scene";
    frame.title = "Animated 3D tour of the current Khoj analysis";
    frame.loading = "lazy";
    frame.className = "scene-frame";
    frame.setAttribute("allowfullscreen", "");
    scenePanel.append(frame);
    const fallbackButton = button("Show scene data instead", "button-secondary spaced-top", async () => {
      try {
        await renderSceneListing();
      } catch (error) {
        showNotice(errorMessage(error), "error");
      }
    });
    fallbackButton.hidden = true;
    frame.addEventListener("error", () => {
      fallbackButton.hidden = false;
      showNotice("The animated scene could not be loaded. You can inspect the available scene data instead.", "warning");
    });
    scenePanel.append(fallbackButton);
    content.append(scenePanel);
  }

  async function renderSceneListing() {
    const data = await api("/api/scenes");
    state.scenes = asArray(data.items);
    if (!state.scenes.length) {
      const empty = element("div", "No scene data is available.", "empty-state");
      content.append(empty);
      return;
    }
    if (state.selectedScene >= state.scenes.length) state.selectedScene = 0;
    const scene = state.scenes[state.selectedScene];
    const choices = state.scenes.map((item, index) => ({
      label: item && (item.title || item.name || item.description)
        ? valueText(item.title || item.name || item.description)
        : `Scene ${index + 1}`,
      value: String(index)
    }));
    const sceneSelect = labelInput("Scene", "scene", { type: "select", options: choices, selected: String(state.selectedScene) });
    sceneSelect.input.addEventListener("change", () => {
      state.selectedScene = Number(sceneSelect.input.value) || 0;
      content.replaceChildren(heading("3D view", "Inspect the scene data returned by the analysis."));
      renderSceneListing().catch(error => showNotice(errorMessage(error), "error"));
    });
    content.append(panel("Scene selection", sceneSelect.wrap));
    content.append(panel("Scene", valueTree(scene)));
    for (const key of ["legend", "points", "links"]) {
      if (scene && Object.prototype.hasOwnProperty.call(scene, key)) {
        content.append(panel(key.charAt(0).toUpperCase() + key.slice(1), valueTree(scene[key])));
      }
    }
  }

  function renderPayments() {
    state.pendingPlan = null;
    addTitle("New payment", "Plan a sequence of payments, review the proposed rows, then add them and check all accounts.");
    const intro = element("p", "Enter one account per line as account ID, bank. Example: ACC000123, HBL. The bank is sent with the account to the planner.");
    intro.className = "help-text";
    const shape = labelInput("How does the money move?", "shape", {
      type: "select", options: SHAPES.map(value => ({ label: value, value }))
    });
    const count = labelInput("Number of accounts", "count", { type: "number", min: 2, max: 15, value: 3, required: true });
    const accounts = labelInput("Accounts and banks", "accounts", {
      multiline: true, rows: 5, required: true, placeholder: "ACC000123, HBL\nACC000456, UBL\nACC000789, MCB Bank"
    });
    const amount = labelInput("Amount (PKR)", "amount", { type: "number", min: 1, value: 50000, required: true });
    const time = labelInput("First payment time", "time", { type: "datetime-local", required: true });
    const gap = labelInput("Minutes between payments", "gap_minutes", { type: "number", min: 1, value: 60, required: true });
    const passOn = labelInput("Passed on at each step (%)", "pass_on", { type: "number", min: 1, max: 100, value: 95, required: true });
    const check = checkInput("New accounts share one device", "share_device", false);
    const paymentForm = document.createElement("form");
    paymentForm.append(intro);
    const grid = element("div", null, "field-grid");
    [shape, count, amount, time, gap, passOn].forEach(field => grid.append(field.wrap));
    paymentForm.append(grid, accounts.wrap, check.wrap);
    const planButton = button("Preview payment plan", "", null, "submit");
    const planActions = element("div", null, "form-actions");
    planActions.append(planButton);
    paymentForm.append(planActions);
    const result = element("div", null, "spaced-top");
    paymentForm.addEventListener("submit", async event => {
      event.preventDefault();
      planButton.disabled = true;
      result.replaceChildren(element("div", "Preparing the payment plan…", "loading"));
      try {
        const accountRows = accounts.input.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
          const comma = line.indexOf(",");
          if (comma < 1 || !line.slice(comma + 1).trim()) {
            throw new Error(`Use "account ID, bank" for each account. Invalid line: ${line}`);
          }
          return { id: line.slice(0, comma).trim(), bank: line.slice(comma + 1).trim() };
        });
        const when = new Date(time.input.value);
        if (Number.isNaN(when.getTime())) throw new Error("Choose a valid first payment time.");
        const plan = await api("/api/payments/plan", { method: "POST", body: {
          shape: shape.input.value,
          count: Number(count.input.value),
          accounts: accountRows,
          amount: Number(amount.input.value),
          time: when.toISOString(),
          gap_minutes: Number(gap.input.value),
          pass_on: Number(passOn.input.value),
          share_device: check.input.checked
        } });
        state.pendingPlan = {
          rows: asArray(plan.rows),
          unknown: asArray(plan.unknown),
          banks: Object.fromEntries(accountRows.map(item => [item.id, item.bank])),
          share_device: check.input.checked
        };
        result.replaceChildren(renderPlan(plan));
      } catch (error) {
        result.replaceChildren(element("div", errorMessage(error), "empty-state"));
      } finally {
        planButton.disabled = false;
      }
    });
    content.append(panel("Plan payments", paymentForm), result);
  }

  function renderPlan(plan) {
    const wrap = element("section", null, "panel");
    wrap.append(element("h2", "Review planned payments"));
    wrap.append(dataTable(asArray(plan.rows), { empty: "The planner returned no payment rows." }));
    const unknown = asArray(plan.unknown);
    if (unknown.length) {
      const warning = element("div", null, "warning-box spaced-top");
      warning.append(element("strong", "New accounts: "));
      warning.append(document.createTextNode(unknown.map(valueText).join(", ")));
      wrap.append(warning);
    }
    const add = button("Add payments and check all accounts", "spaced-top", async () => {
      if (!state.pendingPlan) return;
      add.disabled = true;
      try {
        const result = await api("/api/payments", { method: "POST", body: {
          rows: state.pendingPlan.rows,
          banks: state.pendingPlan.banks,
          share_device: state.pendingPlan.share_device
        } });
        state.pendingPlan = null;
        const findings = asArray(result.new_findings);
        await loadPage("Ranked accounts");
        showNotice(`Added ${valueText(result.count)} payments. ${valueText(result.accounts_checked)} accounts checked.`, "success");
        if (findings.length) content.append(panel("New findings", valueTree(findings)));
      } catch (error) {
        showNotice(errorMessage(error), "error");
        add.disabled = false;
      }
    });
    const actionRow = element("div", null, "form-actions");
    actionRow.append(add);
    wrap.append(actionRow);
    return wrap;
  }

  async function renderTestAccounts() {
    addTitle("Test accounts", "Add the bundled test accounts to the dataset, or remove payments added during testing.");
    const actions = element("div", null, "form-actions");
    const addSamples = button("Add test accounts", "", async () => {
      addSamples.disabled = true;
      try {
        const result = await api("/api/payments/samples", { method: "POST", body: {} });
        await loadPage("Ranked accounts");
        showNotice(`Test accounts added.${result.count === undefined ? "" : ` ${valueText(result.count)} records added.`}`, "success");
      } catch (error) {
        showNotice(errorMessage(error), "error");
        addSamples.disabled = false;
      }
    });
    actions.append(addSamples);
    if (can("remove_payments")) {
      actions.append(button("Remove added payments", "button-danger", async () => {
        if (!window.confirm("Delete all payments added manually, including test payments? Original data stays.")) return;
        try {
          const result = await api("/api/payments", { method: "DELETE" });
          showNotice(`Removed ${valueText(result.count === undefined ? "added" : result.count)} payments.`, "success");
          await loadPage("Ranked accounts");
        } catch (error) {
          showNotice(errorMessage(error), "error");
        }
      }));
    }
    const panelNode = panel("Test data actions", actions);
    panelNode.append(element("p", "Adding sample accounts may create new synthetic records. Removing added payments is available only when your session has that permission."));
    content.append(panelNode);
  }

  async function renderUsers() {
    const data = await api("/api/users");
    state.users = asArray(data.items);
    addTitle("Manage logins", "Create logins, adjust account access, reset passwords, or remove a user.");
    content.append(panel("Current users", dataTable(state.users, { columns: ["name", "role", "access"] })));
    const addPanel = element("section", null, "panel spaced-top");
    addPanel.append(element("h2", "Add a login"));
    const name = labelInput("User name", "name", { required: true, autocomplete: "username" });
    const role = labelInput("Role", "role", { type: "select", options: [
      { label: "Employee", value: "employee" }, { label: "Admin", value: "admin" }
    ] });
    const password = labelInput("Password", "password", { type: "password", required: true, autocomplete: "new-password" });
    const repeat = labelInput("Repeat password", "repeat_password", { type: "password", required: true, autocomplete: "new-password" });
    const first = labelInput("First account number", "first_account", { type: "number", min: 1, value: 1 });
    const count = labelInput("Number of accounts", "account_count", { type: "number", min: 1, value: 100 });
    const allAccounts = checkInput("Allow all accounts", "all_accounts", false);
    const addForm = form([name, role, password, repeat, first, count], "Add user", async dataForm => {
      const pass = fieldValue(dataForm, "password");
      if (pass !== fieldValue(dataForm, "repeat_password")) throw new Error("The passwords do not match.");
      await api("/api/users", { method: "POST", body: {
        name: fieldValue(dataForm, "name"),
        role: fieldValue(dataForm, "role"),
        password: pass,
        repeat_password: fieldValue(dataForm, "repeat_password"),
        first_account: fieldValue(dataForm, "role") === "admin" || allAccounts.input.checked
          ? null : Number(fieldValue(dataForm, "first_account")),
        account_count: fieldValue(dataForm, "role") === "admin" || allAccounts.input.checked
          ? null : Number(fieldValue(dataForm, "account_count"))
      } });
      await loadPage("Manage logins");
      showNotice("User added.", "success");
    });
    addForm.insertBefore(allAccounts.wrap, addForm.querySelector(".form-actions"));
    role.input.addEventListener("change", () => {
      const admin = role.input.value === "admin";
      first.input.disabled = admin;
      count.input.disabled = admin;
      allAccounts.input.disabled = admin;
    });
    addPanel.append(addForm);
    content.append(addPanel);
    const management = element("section", null, "panel spaced-top");
    management.append(element("h2", "Update an existing login"));
    const userOptions = state.users.map(user => ({ label: `${valueText(user.name)} (${valueText(user.role)})`, value: String(user.name) }));
    const selected = labelInput("User", "user", { type: "select", options: userOptions });
    const newFirst = labelInput("First account number", "first_account", { type: "number", min: 1, value: 1 });
    const newCount = labelInput("Number of accounts", "account_count", { type: "number", min: 1, value: 100 });
    const updateAll = checkInput("Allow all accounts", "all_accounts", false);
    const accessForm = form([selected, newFirst, newCount], "Save account access", async formData => {
      const target = fieldValue(formData, "user");
      await api(`/api/users/${encodeURIComponent(target)}/access`, { method: "PATCH", body: {
        first_account: updateAll.input.checked ? null : Number(fieldValue(formData, "first_account")),
        account_count: updateAll.input.checked ? null : Number(fieldValue(formData, "account_count"))
      } });
      await loadPage("Manage logins");
      showNotice(`Access updated for ${target}.`, "success");
    });
    accessForm.insertBefore(updateAll.wrap, accessForm.querySelector(".form-actions"));
    management.append(accessForm);
    const resetPanel = element("section", null, "panel spaced-top");
    resetPanel.append(element("h2", "Reset a user's password"));
    const resetPassword = labelInput("New password", "password", { type: "password", required: true, autocomplete: "new-password" });
    const resetRepeat = labelInput("Repeat password", "repeat_password", { type: "password", required: true, autocomplete: "new-password" });
    const resetForm = form([selectedUserField(userOptions), resetPassword, resetRepeat], "Reset password", async formData => {
      const pass = fieldValue(formData, "password");
      if (pass !== fieldValue(formData, "repeat_password")) throw new Error("The passwords do not match.");
      const target = fieldValue(formData, "user");
      await api(`/api/users/${encodeURIComponent(target)}/reset-password`, { method: "POST", body: {
        password: pass, repeat_password: fieldValue(formData, "repeat_password")
      } });
      showNotice(`Password reset for ${target}.`, "success");
    });
    resetPanel.append(resetForm);
    content.append(resetPanel);
    const removePanel = element("section", null, "panel spaced-top");
    removePanel.append(element("h2", "Remove a login"));
    const removableUsers = userOptions.filter(option => option.value !== String(user.name));
    const removeField = selectedUserField(removableUsers);
    const removeForm = form([removeField], "Remove login", async formData => {
      const target = fieldValue(formData, "user");
      if (!target) throw new Error("There is no other login to remove.");
      if (!window.confirm(`Remove the login "${target}"? They will be signed out.`)) return;
      await api(`/api/users/${encodeURIComponent(target)}`, { method: "DELETE" });
      await loadPage("Manage logins");
      showNotice(`Login ${target} removed.`, "success");
    }, "button-danger");
    removePanel.append(removeForm);
    content.append(removePanel);
  }

  function selectedUserField(options) {
    return labelInput("User", "user", { type: "select", options });
  }

  async function renderDataSource() {
    const data = await api("/api/data-source");
    addTitle("Data source", "Review the source folder and its description. Folder changes are not part of this API contract.");
    const details = element("dl", null, "result-tree");
    for (const [label, value] of [["Path", data.path], ["Description", data.description]]) {
      details.append(element("dt", label));
      details.append(element("dd", valueText(value)));
    }
    content.append(panel("Current data source", details));
  }

  function renderMyAccount() {
    const user = state.session && state.session.user || {};
    addTitle("My account", "Update your password and review your current access.");
    const profile = element("dl", null, "result-tree");
    for (const [key, value] of [["User name", user.name], ["Role", user.role], ["Access", user.access]]) {
      profile.append(element("dt", key));
      profile.append(element("dd", valueText(value)));
    }
    content.append(panel("Account details", profile));
    const oldPassword = labelInput("Current password", "old_password", { type: "password", required: true, autocomplete: "current-password" });
    const password = labelInput("New password", "password", { type: "password", required: true, autocomplete: "new-password" });
    const repeat = labelInput("Repeat new password", "repeat_password", { type: "password", required: true, autocomplete: "new-password" });
    const passwordForm = form([oldPassword, password, repeat], "Change password", async data => {
      const pass = fieldValue(data, "password");
      if (pass !== fieldValue(data, "repeat_password")) throw new Error("The passwords do not match.");
      await api("/api/me/password", { method: "POST", body: {
        old_password: fieldValue(data, "old_password"),
        password: pass,
        repeat_password: fieldValue(data, "repeat_password")
      } });
      showNotice("Password changed.", "success");
    });
    content.append(panel("Change password", passwordForm));
  }

  logoutButton.addEventListener("click", async () => {
    logoutButton.disabled = true;
    try {
      await api("/api/auth/logout", { method: "POST", body: {} });
      state.session = { authenticated: false, needs_setup: false };
      renderAuth();
      showNotice("You have signed out.", "success");
    } catch (error) {
      showNotice(errorMessage(error), "error");
    } finally {
      logoutButton.disabled = false;
    }
  });

  function applyTheme(theme) {
    const selected = theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = selected;
    themeButton.textContent = selected === "dark" ? "Light theme" : "Dark theme";
    themeButton.setAttribute("aria-label", `Switch to ${selected === "dark" ? "light" : "dark"} theme`);
    try { localStorage.setItem("khoj-theme", selected); } catch (_) { /* storage may be disabled */ }
  }
  let savedTheme = "light";
  try { savedTheme = localStorage.getItem("khoj-theme") || "light"; } catch (_) { /* storage may be disabled */ }
  applyTheme(savedTheme);
  themeButton.addEventListener("click", () => {
    applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  });

  document.querySelector(".brand").addEventListener("click", event => {
    event.preventDefault();
    if (state.session && state.session.authenticated) requestPage("Ranked accounts");
  });

  refreshSession();
})();
