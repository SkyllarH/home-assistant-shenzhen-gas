(() => {
  const cardType = "shenzhen-gas-card";
  const editorType = "shenzhen-gas-card-editor";
  if (customElements.get(cardType)) return;

  const formatter = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
  const chinaDate = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Shanghai", year: "numeric", month: "2-digit", day: "2-digit",
  });
  const styles = `
    ha-card { padding: 20px; color: var(--primary-text-color); }
    header, .heading, footer { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
    header { justify-content: flex-start; }
    header img { width: 38px; height: 38px; border-radius: 50%; }
    h2, h3, p { margin: 0; }
    h2 { font-size: 20px; line-height: 1.25; }
    h3, summary { font-size: 14px; font-weight: 650; }
    .muted, .metric span { color: var(--secondary-text-color); font-size: 12px; }
    .balance { margin-top: 16px; padding: 16px; border-radius: 14px;
      background: color-mix(in srgb, var(--primary-color) 11%, var(--card-background-color)); }
    .balance strong { display: block; font-size: clamp(24px, 5vw, 32px); margin-block: 2px; }
    .metrics { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; margin-block: 16px; }
    .metric strong { display: block; margin-top: 4px; overflow-wrap: anywhere; }
    .panel { margin-top: 14px; padding: 12px; border: 1px solid var(--divider-color); border-radius: 12px; }
    .bill { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 6px 12px;
      padding: 9px 0; border-bottom: 1px solid var(--divider-color); font-size: 13px; }
    .bill:last-child { border: 0; padding-bottom: 0; }
    .bill .wide { grid-column: 1 / -1; overflow-wrap: anywhere; }
    .scroll { overflow-x: auto; margin-block: 8px; }
    .bars { min-width: 28rem; display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0,1fr); gap: 3px; }
    .day { background: none; border: 0; padding: 0; color: var(--secondary-text-color);
      display: grid; grid-template-rows: 68px 14px; align-items: end; gap: 4px; text-align: center;
      font-size: 10px; cursor: pointer; }
    .bar { display: block; margin-inline: 13%; border-radius: 3px 3px 1px 1px; background: var(--primary-color); }
    .missing { background: var(--divider-color); }
    select, button.refresh { padding: 5px 8px; border: 1px solid var(--divider-color);
      border-radius: 7px; background: var(--card-background-color); color: var(--primary-text-color); font: inherit; }
    .account { margin-top: 12px; max-width: 100%; }
    summary, button.refresh { cursor: pointer; }
    footer { flex-wrap: wrap; margin-top: 14px; }
    @media (max-width: 350px) { .metrics { grid-template-columns: repeat(2,minmax(0,1fr)); } }
  `;

  function element(tag, className = "", text = "") {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = text;
    return node;
  }

  function format(value, unit) {
    return Number.isFinite(value) ? `${formatter.format(value)} ${unit}` : "—";
  }

  function accounts(hass) {
    return Object.entries(hass?.states || {}).filter(([id, state]) =>
      id.startsWith("sensor.") && state.attributes?.gas_overview);
  }

  function selectFrom(options, value, label) {
    const select = element("select");
    select.setAttribute("aria-label", label);
    for (const [key, title] of options) {
      const option = element("option", "", title);
      option.value = key;
      select.append(option);
    }
    select.value = value;
    return select;
  }

  function monthDetails(month) {
    const [year, index] = month.split("-").map(Number);
    const end = new Date(Date.UTC(year, index, 1));
    const next = end.toISOString().slice(0, 10);
    return {
      length: new Date(end - 86400000).getUTCDate(),
      start: `${month}-01T00:00:00+08:00`,
      end: `${next}T00:00:00+08:00`,
    };
  }

  function dayInShenzhen(time) {
    const parts = Object.fromEntries(chinaDate.formatToParts(time).map(({ type, value }) => [type, value]));
    return `${parts.year}-${parts.month}-${parts.day}`;
  }

  function statisticTimestamp(value) {
    if (typeof value === "number") return value < 1e11 ? value * 1000 : value;
    return Date.parse(value);
  }

  function volumesFromStatistics(rows) {
    const sums = new Map(rows.filter(row => Number.isFinite(row.sum))
      .map(row => [statisticTimestamp(row.start), row.sum]));
    const volumes = new Map();
    for (const [start, sum] of sums) {
      const hour = new Date(start + 8 * 3600000).getUTCHours();
      const before = sums.get(start - 3600000);
      if (hour === 12 && Number.isFinite(before) && sum >= before) {
        volumes.set(dayInShenzhen(start), Number((sum - before).toFixed(9)));
      }
    }
    return volumes;
  }

  class ShenzhenGasCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.openBills = false;
      this.chartRequest = 0;
    }

    static getStubConfig() { return {}; }

    static getConfigElement() { return document.createElement(editorType); }

    getCardSize() { return 7; }

    setConfig(config) {
      if (config.entity && (typeof config.entity !== "string" || !config.entity.startsWith("sensor."))) {
        throw new Error("请选择深圳燃气的「最近账期」实体");
      }
      this.config = config;
      this.render();
    }

    set hass(hass) {
      this._hass = hass;
      const signature = this.config?.entity ? [hass.states[this.config.entity]] :
        accounts(hass).flatMap(([id, state]) => [id, state]);
      if (!this.signature || this.signature.length !== signature.length ||
          signature.some((value, index) => value !== this.signature[index])) {
        this.signature = signature;
        this.render();
      }
    }

    render() {
      if (!this.config || !this._hass) return;
      this.chartRequest += 1;
      const options = accounts(this._hass);
      const id = this.config.entity || this.account || (options.length === 1 ? options[0][0] : "");
      const state = this._hass.states[id];
      const overview = state?.attributes?.gas_overview;
      const bills = state?.attributes?.bills || [];
      const latest = bills[0];
      const card = element("ha-card");
      const header = element("header");
      const logo = element("img");
      logo.src = "/shenzhen_gas/icon.png?v=0.4.0";
      logo.alt = "";
      const title = element("div");
      title.append(element("h2", "", this.config.title || "深圳燃气"),
        element("p", "muted", latest?.period || "用气账单与日历"));
      header.append(logo, title);
      card.append(header);

      if (!this.config.entity && options.length > 1) {
        const select = selectFrom([["", "选择燃气户号"], ...options.map(([key, record]) =>
          [key, record.attributes.gas_overview.title || key])], id, "燃气户号");
        select.className = "account";
        select.addEventListener("change", () => {
          this.account = select.value;
          this.month = undefined;
          this.openBills = false;
          this.render();
        });
        card.append(select);
      }

      if (!overview || state.state === "unavailable") {
        const message = id ? "此户号数据暂不可用" : options.length ? "请选择要查看的户号" : "请先添加深圳燃气集成";
        card.append(element("p", "panel muted", message));
      } else {
        const balance = element("section", "balance");
        balance.append(element("p", "muted", "当前待缴"),
          element("strong", "", format(overview.payable, "元")),
          element("p", "muted", `余额 ${format(overview.balance, "元")}`));
        const metrics = element("div", "metrics");
        for (const [label, value] of [
          ["最近一期用气", format(latest?.usage, "m³")],
          ["最近一期气费", format(latest?.amount, "元")],
          ["累积用气量", format(overview.usage_since_start, "m³")],
        ]) {
          const metric = element("div", "metric");
          metric.append(element("span", "", label), element("strong", "", value));
          metrics.append(metric);
        }

        const billPanel = element("section", "panel");
        billPanel.append(element("h3", "", "最近一期账单"));
        if (latest) billPanel.append(this.bill(latest, state.attributes.lines || []));
        else billPanel.append(element("p", "muted", "暂无账单"));
        card.append(balance, metrics, billPanel);
        if (overview.meter) card.append(this.chart(overview));

        const older = element("details", "panel");
        older.open = this.openBills;
        older.addEventListener("toggle", () => {
          if (older.isConnected) this.openBills = older.open;
        });
        older.append(element("summary", "", "历史账单"));
        for (const bill of bills.slice(1)) older.append(this.bill(bill));
        if (bills.length < 2) older.append(element("p", "muted", "暂无更早的账单"));
        card.append(older, this.footer(id, overview));
      }
      this.shadowRoot.replaceChildren(element("style", "", styles), card);
    }

    bill(bill, lines = []) {
      const row = element("article", "bill");
      row.append(element("strong", "wide", bill.period || bill.month || "账期未知"),
        element("p", "", `用量 · ${format(bill.usage, "m³")}`),
        element("p", "", `金额 · ${format(bill.amount, "元")}`));
      if (bill.due_date) row.append(element("p", "wide muted", `缴费截止 · ${bill.due_date}`));
      for (const line of lines) {
        const name = line.description || (Number.isFinite(line.tier) ? `第 ${line.tier} 阶梯` : "气费");
        row.append(element("p", "wide muted", `${name} · ${format(line.usage, "m³")} · ${format(line.amount, "元")}`));
      }
      return row;
    }

    chart(overview) {
      const panel = element("section", "panel");
      const heading = element("div", "heading");
      const today = dayInShenzhen(Date.now());
      const tip = element("p", "muted", `今日 ${format(overview.today, "m³")} · 昨日 ${format(overview.yesterday, "m³")}`);
      const months = [...new Set([today.slice(0, 7), ...(overview.months || []),
        ...(overview.days || []).map(day => day.date.slice(0, 7))])]
        .filter(month => !overview.start_date || month >= overview.start_date.slice(0, 7))
        .sort().reverse();
      const month = months.includes(this.month) ? this.month : months[0];
      heading.append(element("h3", "", "每日用气"));
      panel.append(heading, tip);
      if (!month) return panel;
      const select = selectFrom(months.map(value => [value, value]), month, "用气月份");
      select.addEventListener("change", () => {
        this.month = select.value;
        this.render();
      });
      heading.append(select);
      const graph = element("div", "scroll");
      const note = element("p", "muted");
      note.setAttribute("aria-live", "polite");
      panel.append(graph, note);

      const { length, start, end } = monthDetails(month);
      const recent = new Map((overview.days || [])
        .filter(row => Number.isFinite(row.usage) && (!overview.start_date || row.date >= overview.start_date))
        .map(row => [row.date, row.usage]));
      const draw = (values, message = "") => {
        const bars = element("div", "bars");
        const days = Array.from({ length }, (_, day) => `${month}-${String(day + 1).padStart(2, "0")}`);
        const max = Math.max(0.001, ...days.map(day => values.get(day) || 0));
        for (const [index, day] of days.entries()) {
          const volume = values.get(day);
          const summary = `${day} · ${Number.isFinite(volume) ? format(volume, "m³") : "无用气记录"}`;
          const button = element("button", "day");
          button.type = "button";
          button.title = summary;
          button.setAttribute("aria-label", summary);
          const bar = element("span", Number.isFinite(volume) ? "bar" : "bar missing");
          bar.style.height = `${Number.isFinite(volume) ? Math.max(3, (volume / max) * 68) : 2}px`;
          button.append(bar, element("span", "", String(index + 1)));
          button.addEventListener("click", () => { note.textContent = summary; });
          bars.append(button);
        }
        graph.replaceChildren(bars);
        note.textContent = message || (days.some(day => values.has(day)) ? "" : "该月暂无用气记录");
      };
      const hasStatistics = overview.statistic_id && overview.months?.includes(month);
      draw(recent, hasStatistics ? "正在读取历史用气…" : "");
      if (hasStatistics) {
        const request = this.chartRequest;
        this._hass.callWS({
          type: "recorder/statistics_during_period", start_time: start, end_time: end,
          statistic_ids: [overview.statistic_id], period: "hour", types: ["sum"],
        }).then(result => {
          if (request !== this.chartRequest) return;
          const volumes = volumesFromStatistics(result[overview.statistic_id] || []);
          for (const [day, value] of recent) volumes.set(day, value);
          draw(volumes);
        }).catch(() => {
          if (request === this.chartRequest) draw(recent, "历史用气暂不可用");
        });
      }
      return panel;
    }

    footer(id, overview) {
      const footer = element("footer");
      const last = new Date(overview.last_refresh);
      footer.append(element("small", "muted", Number.isFinite(last.getTime()) ?
        `上次成功刷新 · ${last.toLocaleString(this._hass.language)}` : ""));
      const button = element("button", "refresh", this.refreshing ? "正在刷新…" : "刷新燃气数据");
      button.type = "button";
      button.disabled = this.refreshing === true;
      const status = element("span", "muted", this.refreshError || "");
      status.setAttribute("aria-live", "polite");
      button.addEventListener("click", async () => {
        if (this.refreshing) return;
        this.refreshing = true;
        this.refreshError = "";
        button.disabled = true;
        button.textContent = "正在刷新…";
        try {
          await this._hass.callService("homeassistant", "update_entity", {}, { entity_id: id });
        } catch {
          this.refreshError = "刷新失败，请稍后重试";
        } finally {
          this.refreshing = false;
          this.render();
        }
      });
      footer.append(button, status);
      return footer;
    }
  }

  class ShenzhenGasCardEditor extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
    }

    setConfig(config) { this.config = config; this.render(); }

    set hass(hass) {
      const options = accounts(hass).map(([id, state]) => [id, state.attributes.gas_overview.title || id]);
      if (JSON.stringify(options) === JSON.stringify(this.options)) return;
      this.options = options;
      this.render();
    }

    render() {
      if (!this.config) return;
      const options = [...(this.options || [])];
      const selected = this.config.entity || "";
      if (selected && !options.some(([id]) => id === selected)) options.push([selected, selected]);
      const select = selectFrom([["", "自动选择"], ...options], selected, "燃气户号");
      select.addEventListener("change", () => {
        const updated = { ...this.config };
        if (select.value) updated.entity = select.value;
        else delete updated.entity;
        this.dispatchEvent(new CustomEvent("config-changed", {
          detail: { config: updated }, bubbles: true, composed: true,
        }));
      });
      const label = element("label", "", "燃气户号 ");
      label.append(select);
      this.shadowRoot.replaceChildren(label);
    }
  }

  customElements.define(editorType, ShenzhenGasCardEditor);
  customElements.define(cardType, ShenzhenGasCard);
  window.customCards ||= [];
  window.customCards.push({
    type: cardType, name: "深圳燃气 · Shenzhen Gas",
    description: "待缴金额、燃气账单与每日用气",
    preview: true,
  });
})();
