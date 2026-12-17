/* Read-only Home Assistant card. The feed supplies plain text and optional photos. */
(() => {
  const tag = "daily-brief-card";
  if (customElements.get(tag)) return;

  const hosts = new Set([
    "images.jpost.com", "cdn1.theyeshivaworld.com", "www.theyeshivaworld.com",
    "static.wixstatic.com", "crownheights.info", "bocaratonjewishnews.com",
    "d2hznbomsf2d97.cloudfront.net",
  ]);
  const colors = new Map([
    ["israel", "#8ddafe"], ["ywn", "#ffda95"], ["boca", "#89e4cd"], ["community", "#d4baff"],
  ]);
  const paths = {
    mast: "M4 6H2v12q0 3 3 3h14q3 0 3-3V3H6v15a2 2 0 0 1-4 0M10 7h8m-8 4h8m-8 4h5",
    road: "M9 3 4 21M15 3l5 18M12 5v3m0 4v3m0 4v2",
    book: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14M6 9l3 1m6 0 3-1",
    news: "M5 4h15v15H5zM8 8h9m-9 4h9m-9 4h5",
  };
  const eastern = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", month: "short", day: "numeric",
  });
  const styles = `
    :host {display:block;min-width:0;color-scheme:dark}
    * {box-sizing:border-box}
    .panel, dialog {
      --blue:#8ddafe;--line:#2d425d;--tone:var(--blue);
      color:#f4f8ff;background:#11243c;border:1px solid #354962;border-radius:19px;
      font:400 15px/1.25 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
      letter-spacing:normal;text-align:left;box-shadow:0 12px 36px #0002;
    }
    .panel {height:var(--height);overflow:hidden;display:grid;grid-template-rows:var(--mast) 1fr}
    button {appearance:none;cursor:pointer;background:none;color:inherit;border:0;
      padding:0;min-width:0;font:inherit;text-align:left;touch-action:manipulation}
    button:focus-visible {outline:3px solid #9eeaff;outline-offset:-3px}
    button:disabled {opacity:.4;cursor:default}
    .mast,.toolbar {display:flex;align-items:center;gap:8px;padding:0 12px;
      background:linear-gradient(110deg,#23436a,#182e4c);font-size:17px;font-weight:630}
    .mast {white-space:nowrap}
    .mast svg {color:var(--blue);flex:none;width:19px;height:19px}
    .age {margin-left:auto;min-width:0;overflow:hidden;text-overflow:ellipsis;
      color:#ccdbec;font-size:12px;font-weight:470}
    .age.warn {color:#ffda95}
    .more {flex:none;align-self:stretch;text-align:right;color:var(--blue);
      font-weight:620;font-size:14px;min-width:54px}
    .more:hover {text-decoration:underline}
    .rows {display:grid;grid-auto-rows:1fr;min-height:0}
    .row {display:grid;grid-template-columns:54px minmax(0,1fr) 10px;gap:9px;
      align-items:center;padding:0 12px;width:100%;min-height:0;overflow:hidden;
      border-top:1px solid var(--line)}
    .row:hover,.row.active {background:#1c3654}
    .row.active {box-shadow:inset 3px 0 var(--tone)}
    .row .media {height:var(--thumb);border-radius:9px}
    .copy {display:grid;min-width:0;gap:2px}
    .copy b {font-size:14.5px;letter-spacing:-.12px;font-weight:550;line-height:16px;
      overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
      max-height:32px;overflow:hidden}
    .copy small {display:flex;gap:7px;min-width:0;color:var(--tone);
      font-size:11.6px;line-height:13px;font-weight:630}
    .copy small span,time {min-width:0;text-overflow:ellipsis;overflow:hidden;white-space:nowrap}
    time {flex-shrink:0;max-width:48%;font-weight:450;color:#c0d2e5}
    .arrow {font-size:21px;color:#b7cbe2}
    .compact .copy {gap:1px}
    .compact .copy b {font-size:13.5px;line-height:14.5px;max-height:29px}
    .compact .copy small {font-size:11px;line-height:12px}
    .compact .row {padding-inline:10px;grid-template-columns:46px minmax(0,1fr) 10px}
    .compact .mast {font-size:16px}
    .empty {align-self:center;padding:16px;text-align:center;color:#c0d2e5}
    .media {position:relative;display:grid;place-items:center;color:var(--tone);
      background:linear-gradient(145deg,#284869,#1e314b);overflow:hidden;pointer-events:none}
    .media svg {width:26px;height:26px}
    .media img {position:absolute;inset:0;width:100%;height:100%;object-fit:cover;
      user-select:none;pointer-events:none;-webkit-touch-callout:none}
    .media.loaded svg {visibility:hidden}
    dialog {padding:0;margin:auto;width:min(680px,calc(100vw - 24px));max-width:none;
      max-height:calc(100vh - 28px);max-height:calc(100dvh - 28px);overflow:auto;
      box-shadow:0 28px 100px #0009;overscroll-behavior:contain}
    dialog::backdrop {background:rgba(2,10,22,.78);backdrop-filter:blur(5px)}
    .toolbar {position:sticky;top:0;z-index:1;justify-content:space-between;
      color:var(--tone);font-size:15px;padding:3px 10px 3px 20px}
    .toolbar button {padding:0 12px;border-radius:11px;color:#f4f8ff;min-height:44px}
    dialog .media {height:clamp(100px,26vh,276px);background:#0c1c30}
    dialog .media svg {width:64px;height:64px}
    dialog .media img {object-fit:contain}
    article {padding:20px 24px;overflow-wrap:anywhere}
    .kicker {font-size:14px;font-weight:610;color:var(--tone)}
    h2 {font-size:clamp(21px,2vw,27px);letter-spacing:-.4px;line-height:1.18;
      font-weight:630;margin:8px 0 12px;color:#f4f8ff}
    p {color:#d9e8fa;margin:0 0 16px;font-size:17px;line-height:1.44;white-space:pre-line}
    .source {color:#afc8e2;font-size:13px;line-height:1.4}
    .tools {position:sticky;bottom:0;padding:12px 20px;display:flex;align-items:center;
      gap:7px;justify-content:space-between;background:#11243c;border-top:1px solid var(--line)}
    .tools button {background:#223e5a;min-height:44px;border-radius:12px;
      font-size:15px;font-weight:580;padding:0 16px;text-align:center}
    .tools button:last-child {color:var(--tone)}
    dialog button:enabled:hover {background:#365270}
    .tools small {color:#bdcfe2;white-space:nowrap}
    @media (max-width:450px) {
      article {padding:14px 16px} p {font-size:15px}
      .tools {padding:9px} .tools button {font-size:14px;padding:0 10px}
      .mast {padding-inline:9px;gap:6px}
    }
  `;

  function node(type, cls = "", value = "") {
    const el = document.createElement(type);
    el.className = cls;
    el.textContent = value;
    return el;
  }

  function button(label, cls, handler) {
    const el = node("button", cls, label);
    el.type = "button";
    el.addEventListener("click", event => {
      event.stopPropagation();
      handler();
    });
    return el;
  }

  function icon(kind) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[kind]);
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("stroke-linecap", "round");
    svg.append(path);
    return svg;
  }

  function media(story) {
    const box = node("span", "media");
    const traffic = /traffic|closure|construction|resurfacing|road work/i.test(story.region + " " + story.title + " " + story.source);
    box.append(icon(traffic ? "road" : story.category === "israel" ? "news" : "book"));
    if (!story.image) return box;
    let url;
    try { url = new URL(story.image); } catch { return box; }
    if (url.protocol !== "https:" || !hosts.has(url.hostname) ||
        url.username || url.password || url.port) return box;
    const img = node("img");
    img.alt = "";
    img.referrerPolicy = "no-referrer";
    img.draggable = false;
    img.onload = () => box.classList.add("loaded");
    img.onerror = () => img.remove();
    box.append(img);
    img.src = url.href;
    return box;
  }

  function dateLabel(story) {
    if (story.date_label) return story.date_label;
    const date = Date.parse(story.published);
    return Number.isFinite(date) ? eastern.format(date) : "";
  }

  class DailyBriefCard extends HTMLElement {
    constructor() {
      super();
      const root = this.attachShadow({mode: "open"});
      this._page = 0;
      this._stories = [];
      this._panel = node("section", "panel");
      this._panel.setAttribute("aria-label", "Daily Brief");
      const mast = node("header", "mast");
      this._age = node("small", "age");
      this._more = button("More ›", "more", () => {
        this._page = this._page + 4 >= this._stories.length ? 0 : this._page + 4;
        this._renderRows();
      });
      this._more.hidden = true;
      this._rows = node("div", "rows");
      mast.append(icon("mast"), "Daily Brief", this._age, this._more);
      this._panel.append(mast, this._rows);

      const dialog = this._dialog = node("dialog");
      dialog.setAttribute("aria-labelledby", "headline");
      const bar = node("div", "toolbar");
      const close = button("Close  ×", "", () => dialog.close());
      close.setAttribute("aria-label", "Close");
      bar.append("Daily Brief", close);
      this._body = node("div");
      this._body.setAttribute("aria-live", "polite");
      const tools = node("div", "tools");
      this._position = node("small");
      this._prev = button("‹ Previous", "", () => this._move(-1));
      this._next = button("Next story ›", "", () => this._move(1));
      tools.append(this._prev, this._position, this._next);
      dialog.append(bar, this._body, tools);
      dialog.addEventListener("click", e => {
        e.stopPropagation();
        if (e.target !== dialog) return;
        const r = dialog.getBoundingClientRect();
        if (e.clientX < r.left || e.clientX > r.right ||
            e.clientY < r.top || e.clientY > r.bottom) dialog.close();
      });
      dialog.addEventListener("close", () => {
        this._active = null;
        this._body.replaceChildren();
        this._highlight();
      });
      root.append(node("style", "", styles), this._panel, dialog);
    }

    setConfig(config) {
      if (!config || typeof config.entity !== "string" || !config.entity.trim()) {
        throw new Error("Choose a Daily Brief entity.");
      }
      if (this._entity !== config.entity) {
        this._dialog.close();
        this._page = 0;
        this._entity = config.entity;
        this._state = undefined;
      }
      const h = this._height = Number.isFinite(config.height)
        ? Math.min(320, Math.max(220, Math.round(config.height))) : 270;
      const mast = h < 244 ? 38 : 44;
      this._panel.classList.toggle("compact", h < 244);
      this._panel.style.setProperty("--height", h + "px");
      this._panel.style.setProperty("--mast", mast + "px");
      this._panel.style.setProperty("--thumb", Math.min(48, Math.floor((h - mast - 2) / 4) - 8) + "px");
      this._refresh();
    }

    getCardSize() { return Math.ceil((this._height || 270) / 50); }

    set hass(value) {
      const state = value?.states?.[this._entity];
      if (state === this._state) return;
      this._state = state;
      this._refresh();
    }

    connectedCallback() { this._refresh(); }

    disconnectedCallback() {
      clearTimeout(this._timer);
      if (this._dialog.open) this._dialog.close();
    }

    _refresh() {
      clearTimeout(this._timer);
      if (!this.isConnected || !this._entity) return;
      const now = Date.now();
      const attrs = this._state?.attributes;
      const data = attrs?.daily_brief === true ? attrs : {};
      const age = now - Date.parse(data.last_updated);
      const min = Math.max(0, Math.floor(age / 60000));
      const ago = !Number.isFinite(min) ? "" : min < 1 ? "Just now" :
        min < 60 ? min + "m ago" : min < 1440 ? Math.floor(min / 60) + "h ago" :
        Math.floor(min / 1440) + "d ago";
      const status = this._state?.state === "unavailable" ? "error" : data.status;
      const warning = status === "error" ? "Offline" : status === "stale" || min >= 65 ? "Stale" :
        status === "partial" ? "Partial" : "";
      this._age.textContent = [warning, ago].filter(Boolean).join(" · ");
      this._age.classList.toggle("warn", Boolean(warning));
      const items = Array.isArray(data.stories) ? data.stories : [];
      const visible = (min >= 120 ? [] : items).filter(s => s && typeof s.title === "string" && s.title.trim()
        && typeof s.id === "string" && s.id && Date.parse(s.expires) > now);
      if (visible.length !== this._stories.length || !visible.length ||
          visible.some((s, i) => s !== this._stories[i])) {
        this._stories = visible;
        if (this._page >= visible.length || visible.length <= 4) this._page = 0;
        this._renderRows();
        if (this._dialog.open) {
          const current = visible.findIndex(s => s.id === this._active);
          if (current < 0) this._dialog.close();
          else this._show(current);
        }
      }
      let delay = 60000;
      for (const story of visible) delay = Math.min(delay, Date.parse(story.expires) - now);
      this._timer = setTimeout(() => this._refresh(), Math.max(100, delay));
    }

    _renderRows() {
      const count = this._stories.length;
      this._more.hidden = count <= 4;
      this._more.textContent = this._page + 4 >= count ? "‹ Top 4" : "More ›";
      this._rows.replaceChildren();
      if (!count) {
        this._rows.append(node("div", "empty", this._state?.attributes?.daily_brief
          ? "No current stories. Check back soon." : "Daily Brief is unavailable."));
        return;
      }
      for (let offset = 0; offset < Math.min(count - this._page, 4); offset++) {
        const i = (this._page + offset) % count;
        const story = this._stories[i];
        const row = button("", "row", () => this._show(i));
        row.setAttribute("aria-haspopup", "dialog");
        row.style.setProperty("--tone", colors.get(story.category) || "#8ddafe");
        row.storyId = story.id;
        const copy = node("span", "copy");
        const meta = node("small");
        meta.append(node("span", "", story.region || story.source), node("time", "", dateLabel(story)));
        const title = node("b", "", story.title);
        title.dir = "auto";
        copy.append(meta, title);
        const arrow = node("span", "arrow", "›");
        arrow.setAttribute("aria-hidden", "true");
        row.append(media(story), copy, arrow);
        this._rows.append(row);
      }
      this._highlight();
    }

    _highlight() {
      for (const row of this._rows.children) {
        row.classList.toggle("active", Boolean(this._active) && row.storyId === this._active);
      }
    }

    _move(delta) {
      const n = this._stories.length;
      if (n) this._show((this._stories.findIndex(s => s.id === this._active) + delta + n) % n);
    }

    _show(index) {
      const story = this._stories[index];
      if (!story || Date.parse(story.expires) <= Date.now()) {
        this._refresh();
        return;
      }
      if (index < this._page || index >= this._page + 4) {
        this._page = index < 4 ? 0 : 4;
        this._renderRows();
      }
      this._active = story.id;
      this._highlight();
      this._dialog.style.setProperty("--tone", colors.get(story.category) || "#8ddafe");
      const article = node("article");
      const headline = node("h2", "", story.title);
      headline.id = "headline";
      headline.dir = "auto";
      const tagLine = [story.region, dateLabel(story)].filter(Boolean).join(" · ");
      article.append(node("div", "kicker", tagLine), headline);
      if (story.summary) {
        const text = node("p", "", story.summary);
        text.dir = "auto";
        article.append(text);
      }
      const published = Date.parse(story.published);
      const calendar = ["Boca Raton Synagogue", "Boca Raton road work", "City of Boca Raton"].includes(story.source);
      const credit = [story.source, !calendar && Number.isFinite(published) ?
        "Published " + eastern.format(published) : ""].filter(Boolean).join(" · ");
      article.append(node("div", "source", credit));
      this._body.replaceChildren(media(story), article);
      this._position.textContent = (index + 1) + " / " + this._stories.length;
      this._prev.disabled = this._next.disabled = this._stories.length < 2;
      if (!this._dialog.open) this._dialog.showModal();
      this._dialog.scrollTop = 0;
    }
  }

  customElements.define(tag, DailyBriefCard);
})();
