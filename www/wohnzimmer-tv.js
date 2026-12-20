// Android TV · Lovelace card. All commands are scoped to this card's two entities.
(() => {
  const tag = "wohnzimmer-tv";
  if (customElements.get(tag)) return;
  const icon = name => `<ha-icon icon="mdi:${name}" aria-hidden="true"></ha-icon>`;
  // Only literals from the template below reach this helper.
  const key = (command, label, glyph, css = "") =>
    `<button type="button" class="${css}" data-key="${command}" title="${label}" aria-label="${label}">${glyph ? icon(glyph) : label}</button>`;
  const states = {
    playing: "Wiedergabe", paused: "Pausiert", stopped: "Gestoppt", buffering: "Lädt",
    error: "Fehler", connecting: "Verbindet", fast_forwarding: "Vorlauf",
    rewinding: "Rücklauf", skipping_to_next: "Weiter", skipping_to_previous: "Zurück"
  };
  const powerStates = new Map([
    ["on","Ein"], ["standby","Standby"], ["turning_on","Startet"],
    ["turning_off","Schaltet aus"]
  ]);
  const powerText = value => powerStates.get(value) || "Unbekannt";
  const deviceName = value => typeof value === "string" ? value.trim() : "";
  const localIcon = path => typeof path === "string" &&
    /^\/wohnzimmer_adb\/app-icons-v1\/[a-z0-9-]+\.png$/.test(path) ? path : "";
  const appList = (installed, shortcuts) => {
    // Keep configured order and labels. Only legacy players need a manual list.
    const automatic = installed !== undefined;
    const available = new Map(), ordered = new Map();
    for (const app of Array.isArray(installed) ? installed : []) {
      const id = app?.package;
      if (typeof id !== "string" || id.length > 255 ||
          !/^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$/.test(id)) continue;
      if (!available.has(id)) available.set(id, {
        source:id, label:deviceName(app.name) || id, icon:localIcon(app.icon)
      });
    }
    for (const [label, source] of Object.entries(shortcuts || {})) {
      if (typeof source !== "string" || !source) continue;
      const match = available.get(source) || [...available.values()].find(app => app.label === source);
      if (automatic && !match) continue;
      const id = match?.source || source;
      if (!ordered.has(id)) ordered.set(id, {
        source:id, label:deviceName(label) || match?.label || id, icon:match?.icon || ""
      });
    }
    for (const [id, app] of available) if (!ordered.has(id)) ordered.set(id, app);
    return [...ordered.values()];
  };
  const clock = seconds => {
    const n = Math.max(0, Math.floor(seconds));
    const pad = x => String(x).padStart(2, "0");
    return (n >= 3600 ? Math.floor(n / 3600) + ":" : "") + pad(Math.floor(n / 60) % 60) + ":" + pad(n % 60);
  };
  const style = `
    :host {display:block; color-scheme:dark; --ink:#f3f8ff; --sub:#afc0d3; --aqua:#71ecda; --edge:#ffffff12}
    * {box-sizing:border-box}
    [hidden] {display:none!important}
    ha-card {display:block; max-width:448px; margin:auto; overflow:hidden; color:var(--ink);
      background:radial-gradient(ellipse at 10% 0%, #173b46 0,transparent 46%),linear-gradient(145deg,#132238,#0c1525 88%);
      border:1px solid #778da54d; border-radius:28px; font:500 14px/1.35 var(--primary-font-family,system-ui)}
    .panel {padding:16px; container-type:inline-size; outline-offset:-4px; border-radius:26px}
    button,select {font:inherit; border:1px solid var(--edge); background:#25364c; color:inherit;
      cursor:pointer; padding:0; border-radius:14px; touch-action:manipulation; min-width:0; min-height:44px;
      transition:background .12s, transform .12s; box-shadow:inset 0 1px 0 #ffffff08,0 2px 3px #0002}
    button {display:flex; align-items:center; justify-content:center; gap:7px; font-weight:600; user-select:none}
    :focus-visible {outline:3px solid #a3f6eb; outline-offset:2px}
    button:disabled,select:disabled {opacity:.42; cursor:default; box-shadow:none}
    @media(hover:hover) {button:hover:enabled,select:hover:enabled {background:#354a62}}
    button:active:enabled, button.hit:enabled {transform:scale(.94); background:#44657a}
    ha-icon {--mdc-icon-size:22px; display:inline-flex; flex:none; pointer-events:none}
    .row {display:flex; align-items:center; gap:9px}
    .cut {min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap}
    header {padding:0 2px 12px}
    header ha-icon {color:var(--aqua)}
    #name {font-size:18px; font-weight:650; letter-spacing:-.3px; flex:1}
    #power {width:44px; border-radius:50%; background:#1b4848; color:var(--aqua)}
    #power.on {background:#492936; color:#ffacb4}
    #power ha-icon {color:inherit}
    #power:hover:enabled {box-shadow:0 0 0 2px currentColor}
    #status {font-size:12px; color:var(--sub)}
    #status::before {content:""; display:inline-block; width:7px; height:7px; background:#8292a6; border-radius:50%; margin-right:6px}
    #status.on::before {background:var(--aqua); box-shadow:0 0 10px #71ecda80}
    .screen {background:linear-gradient(105deg,#071824bd,#0a1422c9); padding:13px 15px; border-radius:18px; border:1px solid #9deee61c}
    #artwork {display:block; width:100%; aspect-ratio:16/9; max-height:218px; object-fit:contain; border-radius:10px; margin-bottom:10px; background:#061321}
    #artwork[data-mode=channel_logo] {height:95px; padding:11px; background:radial-gradient(ellipse at center,#3c5269,#102034)}
    #artwork[data-mode=hdmi_logo] {height:104px; padding:13px; background:radial-gradient(ellipse at center,#294b61,#0a1929)}
    #artwork[data-mode=poster] {height:212px; background:linear-gradient(90deg,#12293b,#081620,#12293b)}
    #appIcon {flex:none; width:44px; height:44px; object-fit:contain; border-radius:11px}
    .info {flex:1; min-width:0}
    #app {color:var(--aqua); font-size:13px; font-weight:650; flex:1}
    #state,#sub,.meta {color:var(--sub); font-size:12px}
    #title {font-size:19px; line-height:1.25; letter-spacing:-.35px; margin:4px 0 1px; font-weight:650;
      overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow-wrap:anywhere}
    #sub {font-size:13px; margin-top:3px}
    #audio {font-size:12px; color:var(--sub); margin-top:7px; gap:6px}
    #audio ha-icon {--mdc-icon-size:16px; color:var(--aqua)}
    #ports {display:grid; gap:4px; margin-top:12px; font-size:12px}
    #ports .row {padding:8px 10px; background:#ffffff08; border:1px solid var(--edge); border-radius:11px; color:var(--sub)}
    #ports .active {border-color:#4baca3; color:var(--aqua); background:#1a4148}
    #ports .cut {flex:1; color:var(--ink); font-size:13px}
    #time {margin-top:9px; font-size:11px; color:var(--sub); font-variant-numeric:tabular-nums}
    #bar {height:4px; flex:1; border-radius:3px; background:#30465a; overflow:hidden}
    #fill {height:100%; background:var(--aqua); transform-origin:left}
    .grid {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; margin-top:12px}
    .nav button {font-size:12px; background-color:#ffffff0b}
    .nav button:nth-child(2) {color:var(--aqua)}
    .nav ha-icon {--mdc-icon-size:20px}
    .controls {display:grid; grid-template-columns:1fr min(59%,212px) 1fr; gap:8px; align-items:center; margin:15px 0}
    .rocker {background:#1d2c41; border:1px solid var(--edge); border-radius:32px; width:100%; max-width:62px;
      justify-self:center; display:grid; overflow:hidden; grid-template-rows:1fr auto 1fr; height:100%; min-height:144px; max-height:183px}
    .rocker button,.pad button {background:transparent; border:none; box-shadow:none; border-radius:28px; min-height:0}
    .rocker button:focus-visible {outline-offset:-4px}
    .readout {display:grid; text-align:center; justify-items:center; gap:3px; color:var(--sub); font-size:12px; font-variant-numeric:tabular-nums}
    .readout ha-icon {--mdc-icon-size:18px}
    .pad {display:grid; grid-template:repeat(3,1fr)/repeat(3,1fr); aspect-ratio:1; border-radius:50%; position:relative;
      background:linear-gradient(160deg,#344d67,#1d3048 70%); border:1px solid #6889aa4d;
      box-shadow:0 5px 13px #03091475,inset 0 1px 2px #ffffff17,inset 0 -3px 4px #0e162a77}
    .pad button {border-radius:50%}
    .pad ha-icon {--mdc-icon-size:30px}
    .pad .up {grid-area:1/2}
    .pad .left {grid-area:2/1}
    .pad .right {grid-area:2/3}
    .pad .down {grid-area:3/2}
    .pad .ok {grid-area:2/2; color:#072f34; background:var(--aqua); box-shadow:0 0 0 5px #112337,0 5px 12px #0006; font-size:16px; font-weight:750}
    .pad .ok:hover:enabled {background:#b0f8ef}
    .transport {grid-template-columns:repeat(6,1fr); gap:5px; margin:0}
    .transport button {border-radius:50%; width:100%; aspect-ratio:1; max-width:50px; min-height:0; justify-self:center}
    .transport .play {background:var(--aqua); color:#072f34}
    .transport .play:hover:enabled {background:#b0f8ef}
    .transport .mute[aria-pressed=true] {background:#582f3e; color:#ffbdc3}
    .transport ha-icon {--mdc-icon-size:21px}
    #launcher {margin-top:16px; border-top:1px solid var(--edge)}
    .app-heading {min-height:44px; justify-content:space-between}
    .app-heading strong {font-size:14px; font-weight:650}
    #appsToggle {font-size:12px; color:var(--aqua); background:none; border:none; box-shadow:none; padding:0 5px}
    .apps {margin-top:0}
    .apps button {padding:9px 5px; font-size:12px; background:#142839; flex-direction:column; gap:5px}
    .apps .cut {max-width:100%}
    .apps img,.initials {width:36px; height:36px; border-radius:10px; object-fit:contain}
    .initials {display:grid; place-items:center; background:#28465c; color:#b6f3eb; font-size:15px}
    .apps button[aria-current=true] {background:#1a4148; border-color:#4baca3; color:var(--aqua)}
    .tools {grid-template-columns:minmax(0,1fr) auto}
    select,#more {background-color:#ffffff0a; color:#d5e0ed; font-size:13px; padding:0 12px}
    option {background:#142439; color:var(--ink)}
    #more ha-icon {--mdc-icon-size:17px}
    #extra {margin-top:12px; border-top:1px solid var(--edge)}
    .numbers {grid-template-columns:repeat(4,1fr)}
    .colors {grid-template-columns:repeat(4,1fr); margin-top:8px}
    .colors button:after {content:""; height:7px; width:25px; border-radius:8px; background:#ff7f88}
    .colors button:nth-child(2):after {background:#70dda2}
    .colors button:nth-child(3):after {background:#f8cf66}
    .colors button:nth-child(4):after {background:#69b1ff}
    .meta {overflow-wrap:anywhere; margin-top:12px; line-height:1.6; white-space:pre-line}
    #error {background:#452c3b; color:#ffd2d4; padding:10px 12px; border-radius:12px; margin-top:10px; font-size:13px; overflow-wrap:anywhere}
    @container(max-width:305px) {.nav span {display:none} .controls {gap:4px} #name {font-size:16px} .transport {gap:2px} .grid {column-gap:4px} #more {padding:0 8px} }
    @media(prefers-reduced-motion:reduce) {button {transition:none}}
  `;
  const nav = (cmd, text, glyph) => key(cmd,text,glyph).replace("</button>",`<span>${text}</span></button>`);
  const markup = `
    <style>${style}</style>
    <ha-card><div class="panel" tabindex="0" role="group" aria-label="Fernbedienung. Mit den Pfeiltasten navigieren.">
      <header class="row">${icon("television")}<span class="cut" id="name"></span><span id="status"></span>
        <button id="power" aria-label="Ein oder ausschalten" title="Ein oder ausschalten">${icon("power")}</button>
      </header>
      <div class="screen">
        <img id="artwork" alt="Aktuelles Medienbild" hidden>
        <div class="row">
          <img id="appIcon" alt="" hidden>
          <div class="info">
            <div class="row"><span id="app" class="cut"></span><span id="state"></span></div>
            <div id="title"></div><div class="cut" id="sub"></div>
          </div>
        </div>
        <div id="audio" class="row" hidden>${icon("speaker")}<span id="audioText" class="cut"></span></div>
        <div class="row" id="time" hidden><span id="elapsed"></span><div id="bar"><div id="fill"></div></div><span id="duration"></span></div>
      </div>
      <div id="error" role="alert" hidden></div>
      <div class="grid nav">${nav("BACK","Zurück","arrow-left")}${nav("HOME","Home","home-outline")}${nav("MENU","Menü","menu")}</div>
      <div class="controls">
        <div class="rocker">
          ${key("VOLUME_UP","Lauter","plus")}
          <div class="readout" id="volume">${icon("volume-high")}<span id="level"></span></div>
          ${key("VOLUME_DOWN","Leiser","minus")}
        </div>
        <div class="pad">
          ${key("UP","Hoch","chevron-up","up")}${key("LEFT","Links","chevron-left","left")}
          ${key("CENTER","OK","","ok")}${key("RIGHT","Rechts","chevron-right","right")}${key("DOWN","Runter","chevron-down","down")}
        </div>
        <div class="rocker">
          ${key("CHANNEL_UP","Nächster Sender","plus")}
          <div class="readout">${icon("television-classic")}<span>Kanal</span></div>
          ${key("CHANNEL_DOWN","Vorheriger Sender","minus")}
        </div>
      </div>
      <div class="grid transport">
        ${key("MUTE","Stumm","volume-off","mute")}${key("PREVIOUS","Vorheriger Titel","skip-previous")}
        ${key("REWIND","Zurückspulen","rewind")}${key("PLAY_PAUSE","Wiedergabe oder Pause","play-pause","play")}
        ${key("FAST_FORWARD","Vorspulen","fast-forward")}${key("NEXT","Nächster Titel","skip-next")}
      </div>
      <section id="launcher" aria-label="Apps" hidden>
        <div class="row app-heading"><strong>Apps</strong>
          <button type="button" id="appsToggle" aria-controls="apps" aria-expanded="false" hidden></button>
        </div>
        <div id="apps" class="grid apps"></div>
      </section>
      <div class="grid tools">
        <select id="sources" aria-label="Quelle wählen"></select>
        <button id="more" aria-controls="extra" aria-expanded="false">${icon("dialpad")}Mehr</button>
      </div>
      <div id="extra" hidden>
        <div id="ports" role="group" aria-label="HDMI-Anschlüsse" hidden></div>
        <div class="grid numbers">
          ${[1,2,3].map(n=>key(n,n)).join("")}${key("INFO","Info","information-outline")}
          ${[4,5,6].map(n=>key(n,n)).join("")}${key("SETTINGS","Einstellungen","cog-outline")}
          ${[7,8,9].map(n=>key(n,n)).join("")}${key("STOP","Stopp","stop")}
          ${key(0,0,"","zero").replace('class="zero"','style="grid-column:2"')}
        </div>
        <div class="grid colors">${[["RED","Rot"],["GREEN","Grün"],["YELLOW","Gelb"],["BLUE","Blau"]].map(([cmd,label])=>key(cmd,label).replace(">"+label+"</button>","></button>")).join("")}</div>
        <div id="meta" class="meta"></div>
      </div>
    </div></ha-card>`;
  class TvRemote extends HTMLElement {
    constructor() {
      super();
      const root = this.attachShadow({mode:"open"});
      root.innerHTML = markup;
      this.ui = Object.fromEntries([...root.querySelectorAll("[id]")].map(el => [el.id, el]));
      this.keys = [...root.querySelectorAll("[data-key]")];
      this.keys.forEach(b => b.onclick = () => this.send(b.dataset.key));
      const u = this.ui;
      for (const img of [u.artwork, u.appIcon]) {
        img.onload = () => { img.hidden = !img.getAttribute("src"); };
        img.onerror = () => { img.hidden = true; };
      }
      u.power.onclick = () => this.call("toggle");
      u.sources.onchange = () => {
        const source = u.sources.value;
        u.sources.selectedIndex = 0;
        if (source) this.call("select_source", {source});
      };
      u.more.onclick = () => {
        u.extra.hidden = !u.extra.hidden;
        u.more.setAttribute("aria-expanded", String(!u.extra.hidden));
      };
      u.appsToggle.onclick = () => {
        this.expanded = !this.expanded;
        this.showAppRows();
      };
      root.addEventListener("keydown", e => {
        if (e.target === u.sources || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
        const code = ({ArrowUp:"UP", ArrowDown:"DOWN", ArrowLeft:"LEFT", ArrowRight:"RIGHT",
          Enter:"CENTER", Backspace:"BACK", Home:"HOME"})[e.key];
        if (!code || (e.key === "Enter" && e.target.tagName === "BUTTON")) return;
        const b = this.keys.find(el => el.dataset.key === code);
        if (!b || b.disabled) return;
        e.preventDefault();
        e.stopPropagation();
        if (e.repeat && (!e.key.startsWith("Arrow") || performance.now() - this.lastKey < 180)) return;
        this.lastKey = performance.now();
        b.classList.add("hit");
        setTimeout(() => b.classList.remove("hit"), 130);
        b.click();
      });
    }

    setConfig(config) {
      if (!config.entity?.startsWith("media_player.") || !config.remote?.startsWith("remote.")) {
        throw new Error("Bitte entity (media_player) und remote (remote) angeben.");
      }
      this.cfg = config;
      const u = this.ui;
      u.name.textContent = config.name || "Android TV Plus";
      this.appKey = null;
      this.expanded = false;
      this.sourceKey = null;
      this.render();
    }

    set hass(value) {
      const first = !this.ha;
      this.ha = value;
      if (!this.cfg) return;
      if (first || value.states[this.cfg.entity] !== this.player || value.states[this.cfg.remote] !== this.remote) this.render();
    }
    connectedCallback() { this.render(); }
    disconnectedCallback() { clearInterval(this.timer); clearTimeout(this.errorTimer); this.ui.error.hidden = true; }
    getCardSize() {
      const count = this.ui.apps.children.length;
      const rows = Math.ceil((this.expanded ? count : Math.min(6,count)) / 3);
      return 12 + (rows ? 1 + Math.ceil(1.5 * rows) : 0);
    }
    send(command) { return this.call("send_command", {command}); }
    async call(action, data = {}) {
      const remote = action === "send_command";
      try {
        await this.ha.callService(remote ? "remote" : "media_player", action, {
          entity_id: remote ? this.cfg.remote : this.cfg.entity, ...data
        });
      } catch (e) {
        const el = this.ui.error;
        el.textContent = e?.message || "Befehl fehlgeschlagen. Verbindung zum Fernseher prüfen.";
        el.hidden = false;
        clearTimeout(this.errorTimer);
        this.errorTimer = setTimeout(() => el.hidden = true, 6000);
      }
    }

    showImage(img, path) {
      if ((img.getAttribute("src") || "") === path) return;
      img.hidden = true;
      if (path) img.src = path;
      else img.removeAttribute("src");
    }

    showAppRows() {
      const {apps, appsToggle} = this.ui;
      const count = apps.children.length;
      appsToggle.hidden = count <= 6;
      if (appsToggle.hidden) this.expanded = false;
      appsToggle.textContent = this.expanded ? "Weniger" : "Alle anzeigen (" + count + ")";
      appsToggle.setAttribute("aria-expanded", String(this.expanded));
      for (let i = 0; i < count; i++) apps.children[i].hidden = !this.expanded && i >= 6;
    }

    showApps(attributes, on, hdmi) {
      const list = appList(attributes.launchable_apps, this.cfg.apps);
      const {apps, launcher} = this.ui;
      const entity = this.cfg.entity;
      const signature = JSON.stringify([entity, list]);
      if (this.appKey !== signature) {
        this.appKey = signature;
        launcher.hidden = !list.length;
        apps.replaceChildren(...list.map(({source, label, icon}) => {
          const b = document.createElement("button");
          b.type = "button";
          b.dataset.source = source;
          b.title = label;
          b.setAttribute("aria-label", label + " starten");
          const initials = document.createElement("span");
          initials.className = "initials";
          initials.setAttribute("aria-hidden", "true");
          initials.textContent = label.split(/\s+/).slice(0,2).map(word => [...word][0]).join("").toUpperCase();
          b.append(initials);
          if (icon) {
            const image = document.createElement("img");
            image.alt = "";
            image.loading = "lazy";
            image.hidden = true;
            image.onload = () => { image.hidden = false; initials.hidden = true; };
            image.onerror = () => { image.hidden = true; initials.hidden = false; };
            image.src = icon;
            b.append(image);
          }
          const name = document.createElement("span");
          name.className = "cut";
          name.textContent = label;
          b.append(name);
          b.onclick = async () => {
            if (b.disabled || b.hidden || b.isConnected === false || this.appKey !== signature ||
                this.ha.states[entity] !== this.player || this.launching) return;
            this.launching = true;
            try { await this.call("select_source", {source}); }
            finally { this.launching = false; }
          };
          return b;
        }));
        this.showAppRows();
      }
      for (const b of apps.children) {
        b.disabled = !on;
        b.setAttribute("aria-current",String(on && !hdmi && attributes.app_id === b.dataset.source));
      }
    }

    showPorts(ports, hdmi) {
      const signature = JSON.stringify([hdmi,ports]);
      if (signature === this.portKey) return;
      this.portKey = signature;
      const el = this.ui.ports;
      const rows = [];
      for (const [id, port] of Object.entries(ports || {})) {
        if (!/^[1-9]\d*$/.test(id) || !port || typeof port !== "object") continue;
        const row = document.createElement("div");
        const input = "HDMI " + id;
        const active = hdmi === input && port.active === true;
        row.className = active ? "row active" : "row";
        if (active) row.setAttribute("aria-current","true");
        const label = document.createElement("b"), name = document.createElement("span"), state = document.createElement("span");
        label.textContent = input + (port.arc_capable === true ? " · ARC" : "");
        name.className = "cut";
        name.textContent = deviceName(port.name) || "–";
        state.textContent = powerText(port.power);
        row.title = [input, deviceName(port.name), state.textContent,
          port.cec_capable === true && "CEC-fähig", port.arc_capable === true && "ARC-fähig"].filter(Boolean).join(" · ");
        row.append(label,name,state);
        rows.push(row);
      }
      el.replaceChildren(...rows);
      el.hidden = !rows.length;
    }

    render() {
      if (!this.cfg || !this.ha) return;
      const c = this.cfg, u = this.ui;
      this.player = this.ha.states[c.entity];
      this.remote = this.ha.states[c.remote];
      const p = this.player, a = p?.attributes || {};
      const missing = !p || ["unknown","unavailable"].includes(p.state);
      const on = !missing && !["off","standby"].includes(p.state);
      const connected = on && this.remote && this.remote.state !== "unavailable";
      const mode = a.session_state || p?.state;
      const app = a.app_name || a.app_id;
      const hdmi = on && typeof a.hdmi_input === "string" && /^HDMI [1-9]\d*$/.test(a.hdmi_input) ? a.hdmi_input : "";
      const port = hdmi && a.hdmi_ports?.[hdmi.slice(5)];
      const active = port?.active === true ? port : null;
      const device = hdmi && (deviceName(a.hdmi_device) || deviceName(active?.name));
      const title = device || hdmi || a.media_title;
      const arc = a.arc_established === true ? "ARC aktiv" : a.arc_established === false ? "ARC inaktiv" : "";
      const audio = [deviceName(a.hdmi_audio_device), arc].filter(Boolean).join(" · ");
      const subtitle = [...new Set([a.media_artist, a.session_subtitle, a.session_description].filter(x => x && x !== title))].join(" · ");
      const appIcon = on && !hdmi && app ? localIcon(a.app_icon) : "";
      const picture = on && a.artwork_type !== "app_icon" &&
        Boolean(hdmi) === (a.artwork_type === "hdmi_logo") && typeof a.entity_picture === "string" &&
        a.entity_picture.startsWith("/api/media_player_proxy/") ? a.entity_picture : "";
      u.artwork.dataset.mode = a.artwork_type || "";
      u.artwork.alt = hdmi ? "Gerätelogo" : "Aktuelles Medienbild";
      this.showImage(u.artwork, picture);
      this.showImage(u.appIcon, appIcon);
      u.power.disabled = missing;
      u.power.classList.toggle("on", on);
      u.status.classList.toggle("on", on);
      u.status.textContent = missing ? "Offline" : on ? "An" : "Aus";
      u.app.textContent = hdmi ? "Aktiver Eingang" : on && app ? (title && title !== app ? app : "Aktive App") : "Android TV";
      u.state.textContent = hdmi ? powerText(a.hdmi_power ?? active?.power) :
        on ? (states[mode] || (a.session_package ? "Bereit" : "Keine Session")) : "";
      u.title.textContent = on ? title || app || a.source || "Keine aktive App" : missing ? "TV nicht erreichbar" : "Fernseher ausgeschaltet";
      u.title.title = u.title.textContent;
      u.sub.textContent = on ? [device && hdmi, !connected ? "Fernbedienung nicht verfügbar" : !hdmi && subtitle].filter(Boolean).join(" · ") : "";
      u.sub.hidden = !u.sub.textContent;
      u.sub.title = u.sub.textContent;
      u.audioText.textContent = hdmi ? audio : "";
      u.audio.hidden = !u.audioText.textContent;
      u.audio.title = u.audioText.textContent;
      this.showPorts(on && a.hdmi_ports, hdmi);
      u.level.textContent = !on ? "–" : a.is_volume_muted ? "Stumm" : Number.isFinite(a.volume_level) ? Math.round(a.volume_level * 100) + " %" : "Ton";
      u.volume.title = a.volume_source || "Lautstärke";
      u.meta.textContent = on ? [
        hdmi && "Quelle · " + hdmi, device && "Gerät · " + device,
        audio && "HDMI-Audio · " + audio,
        typeof a.earc_enabled === "boolean" && "eARC-Einstellung · " + (a.earc_enabled ? "Ein" : "Aus"),
        app && "App · " + app,
        (a.session_title || (!hdmi && title)) && "Titel · " + (a.session_title || title), subtitle,
        a.session_package && "Session · " + a.session_package,
        a.volume_source && "Ton · " + a.volume_source
      ].filter(Boolean).join("\n") : "";
      for (const b of this.keys) {
        b.disabled = !connected;
        if (b.dataset.key === "MUTE") b.setAttribute("aria-pressed", String(on && !!a.is_volume_muted));
      }
      this.showApps(a, on, hdmi);
      const sources = [...new Set((c.inputs || a.source_list || []).filter(x => typeof x === "string" && x))];
      const sourceKey = JSON.stringify(sources);
      if (sourceKey !== this.sourceKey) {
        u.sources.replaceChildren(new Option("Quelle wählen",""), ...sources.map(s => new Option(s,s)));
        this.sourceKey = sourceKey;
      }
      u.sources.disabled = !on || !sources.length;
      if (u.sources.getRootNode().activeElement !== u.sources) {
        u.sources.value = hdmi && sources.includes(hdmi) ? hdmi : "";
      }
      clearInterval(this.timer);
      u.time.hidden = !on || !!hdmi || !Number.isFinite(a.media_position) || a.media_position < 0;
      if (u.time.hidden) return;
      const duration = a.media_duration > 0 ? a.media_duration : null;
      u.bar.hidden = !duration;
      u.duration.textContent = duration ? clock(duration) : "";
      const start = Date.parse(a.media_position_updated_at);
      const moving = mode === "playing" && Number.isFinite(start);
      const tick = () => {
        const elapsed = moving ? Math.max(0, (Date.now() - start) / 1000) * (a.session_speed ?? 1) : 0;
        const pos = Math.min(duration || Infinity, a.media_position + elapsed);
        u.elapsed.textContent = clock(pos);
        if (duration) u.fill.style.transform = "scaleX(" + Math.max(0, pos / duration) + ")";
      };
      tick();
      if (this.isConnected && moving) this.timer = setInterval(tick, 1000);
    }
  }
  customElements.define(tag, TvRemote);
  window.customCards = window.customCards || [];
  window.customCards.push({type:tag, name:"Android TV Plus", description:"Android TV mit App, MediaSession und Fernbedienung"});
})();
