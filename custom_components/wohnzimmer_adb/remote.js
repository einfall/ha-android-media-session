// Home Assistant loads this module once for our players and remotes.
const TAG = "wohnzimmer-adb-more-info";
const ACTIVITY_TAG = "wohnzimmer-adb-activities";
const DOMAIN = "wohnzimmer_adb";
const APP_ICON = /^\/wohnzimmer_adb\/app-icons-v1\/[a-z0-9-]+\.png$/;
const PACKAGE = /^[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z][a-zA-Z0-9_]*)+$/;
const KEYS = [
  ["BACK", "arrow-left", "Zurück", "Back"],
  ["HOME", "home-outline", "Startseite", "Home"],
  ["MENU", "menu", "Menü", "Menu"],
  ["UP", "chevron-up", "Nach oben", "Up"],
  ["LEFT", "chevron-left", "Nach links", "Left"],
  ["CENTER", null, "OK", "OK"],
  ["RIGHT", "chevron-right", "Nach rechts", "Right"],
  ["DOWN", "chevron-down", "Nach unten", "Down"],
  ["VOLUME_UP", "volume-plus", "Lauter", "Volume up"],
  ["MUTE", "volume-mute", "Stumm", "Mute"],
  ["VOLUME_DOWN", "volume-minus", "Leiser", "Volume down"],
];

const styles = `
  :host, more-info-content { display: block; }
  [hidden] { display: none !important; }
  .app {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 9px;
    max-width: 420px;
    margin: 16px auto 0;
    font-weight: 500;
    font-size: 14px;
    color: var(--primary-text-color);
  }
  .app::before, .app::after {
    content: "";
    flex: 1;
    border-top: 1px solid var(--divider-color);
    margin-inline: 5px;
  }
  .app img { width: 34px; height: 34px; border-radius: 9px; object-fit: contain; }
  .app span { max-width: 55%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .app:not([hidden]) + .remote { border: 0; margin-top: 0; padding-top: 12px; }
  .remote {
    --key: clamp(44px, 5.5vh, 52px);
    display: flex;
    align-items: center;
    justify-content: space-evenly;
    gap: 4px;
    direction: ltr;
    margin: 20px auto 0;
    padding-top: 16px;
    border-top: 1px solid var(--divider-color);
    max-width: 420px;
  }
  .side, .pad { display: grid; grid-auto-rows: var(--key); }
  .side { gap: 4px; }
  .pad {
    grid-template-columns: repeat(3, var(--key));
    grid-template-areas: ". UP ." "LEFT CENTER RIGHT" ". DOWN .";
    padding: 4px;
    background: var(--secondary-background-color);
    border-radius: 50%;
  }
  button {
    display: grid;
    place-items: center;
    width: var(--key);
    height: var(--key);
    border: 0;
    border-radius: 50%;
    padding: 0;
    cursor: pointer;
    background: transparent;
    color: var(--primary-text-color);
    font: inherit;
    font-weight: 600;
    touch-action: manipulation;
    -webkit-tap-highlight-color: transparent;
  }
  .side button { background: var(--secondary-background-color); }
  .pad button { --mdc-icon-size: 30px; }
  .pad .ok, button[aria-pressed="true"] {
    color: var(--text-primary-color, white);
    background: var(--primary-color);
  }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  @media (hover: hover) {
    button:enabled:hover { box-shadow: inset 0 0 0 2px var(--primary-color); }
  }
  button:enabled:active { transform: scale(.92); opacity: .7; }
  button:disabled { opacity: .45; cursor: default; }
  [role=status] { text-align: center; color: var(--secondary-text-color); font-size: .9em; }
  [role=status]:not(:empty) { margin-top: 10px; }
  .launcher {
    color: var(--primary-text-color);
    max-width: 420px;
    margin: 18px auto 0;
    border-top: 1px solid var(--divider-color);
  }
  .launcher h3 { margin: 14px 0 8px; font-size: 14px; font-weight: 600; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(70px, 1fr));
    gap: 6px 4px;
    padding: 4px;
    max-height: clamp(155px, 34vh, 250px);
    overflow-y: auto;
    scrollbar-width: thin;
  }
  .grid button {
    grid-template-columns: minmax(0, 1fr);
    width: 100%;
    height: auto;
    padding: 6px 2px;
    gap: 6px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 500;
    line-height: 16px;
  }
  .tile {
    display: grid;
    grid-template: 100% / 100%;
    place-items: center;
    width: 44px;
    height: 44px;
    border-radius: 11px;
    overflow: hidden;
    background: var(--secondary-background-color);
    font-size: 17px;
    font-weight: 600;
    box-shadow: 0 0 0 1px var(--divider-color);
  }
  .tile img { width: 100%; height: 100%; object-fit: contain; }
  .caption { max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .grid [aria-current=true] { font-weight: 700; }
  .grid [aria-current=true] .tile { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .grid [aria-busy=true] { opacity: .6; cursor: progress; }
  @media (max-width: 340px) { .remote { --key: 44px; } }
`;

// Never infer an entity ID from a name, or use a remote from a different integration.
function findRemote(entities, id) {
  const player = entities?.[id];
  if (!id?.startsWith("media_player.") || player?.platform !== DOMAIN || !player.device_id) return;
  const matches = Object.values(entities).filter(entity =>
    entity.entity_id.startsWith("remote.") && entity.platform === DOMAIN &&
    entity.device_id === player.device_id
  );
  return matches.length === 1 ? matches[0].entity_id : undefined;
}

class TVMoreInfo extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({mode: "open"});
    const style = document.createElement("style");
    style.textContent = styles;
    this.native = document.createElement("more-info-content");
    this.app = document.createElement("div");
    this.app.className = "app";
    this.app.hidden = true;
    this.logo = document.createElement("img");
    this.logo.alt = "";
    this.logo.onerror = () => { this.app.hidden = true; };
    this.appName = document.createElement("span");
    this.app.append(this.logo, this.appName);
    this.panel = document.createElement("div");
    this.panel.className = "remote";
    this.panel.setAttribute("role", "group");
    this.panel.hidden = true;
    const groups = ["side", "pad", "side"].map(name => {
      const group = document.createElement("div");
      group.className = name;
      this.panel.append(group);
      return group;
    });
    this.buttons = KEYS.map(([command, icon], index) => {
      const button = document.createElement("button");
      button.type = "button";
      if (icon) {
        const glyph = document.createElement("ha-icon");
        glyph.setAttribute("icon", "mdi:" + icon);
        glyph.setAttribute("aria-hidden", "true");
        button.append(glyph);
      } else {
        button.textContent = "OK";
        button.className = "ok";
      }
      const group = index < 3 ? 0 : index < 8 ? 1 : 2;
      if (group === 1) button.style.gridArea = command;
      button.onclick = () => this.send(command);
      groups[group].append(button);
      return button;
    });
    this.message = document.createElement("div");
    this.message.setAttribute("role", "status");
    this.launcher = document.createElement("section");
    this.launcher.className = "launcher";
    this.launcher.hidden = true;
    this.heading = document.createElement("h3");
    this.heading.id = "installed-apps";
    this.launcher.setAttribute("aria-labelledby", this.heading.id);
    this.grid = document.createElement("div");
    this.grid.className = "grid";
    this.launcher.append(this.heading, this.grid);
    root.append(style, this.native, this.app, this.panel, this.message, this.launcher);
  }

  connectedCallback() {
    // A module may finish loading after HA has already assigned the properties.
    for (const key of ["hass", "stateObj", "entry", "editMode", "data"]) {
      if (Object.hasOwn(this, key)) {
        const value = this[key];
        delete this[key];
        this[key] = value;
      }
    }
  }

  set hass(value) {
    this.native.hass = value;
    this.refresh();
  }

  set stateObj(value) {
    if (this.player === value) return;
    this.player = value;
    // Keep HA's native media controls. Remove the selector on a copy only, so
    // the nested more-info-content imports the original control without recursion.
    const attributes = {...value?.attributes};
    delete attributes.custom_ui_more_info;
    // The native player already shows the logo when there is no cover.
    const icon = attributes.app_icon;
    const show = value && !["off", "unavailable", "unknown"].includes(value.state) &&
      !attributes.hdmi_input && attributes.artwork_type !== "app_icon" &&
      typeof icon === "string" && APP_ICON.test(icon);
    const url = show ? icon : "";
    if (url !== this.logoPath) {
      this.logoPath = url;
      this.app.hidden = !url;
      if (url) this.logo.src = url;
      else this.logo.removeAttribute("src");
    }
    this.appName.textContent = show ? attributes.app_name || "" : "";
    this.native.stateObj = value && {...value, attributes};
    this.refresh();
  }

  set entry(value) { this.native.entry = value; }
  set editMode(value) { this.native.editMode = value; }
  set data(value) { this.native.data = value; }

  refresh() {
    const hass = this.native.hass;
    const id = this.player?.entity_id;
    if (this.playerId !== id || this.registry !== hass?.entities) {
      this.registry = hass?.entities;
      this.playerId = id;
      this.target = findRemote(this.registry, id);
      this.message.textContent = "";
    }
    const de = (hass?.language || "").startsWith("de");
    const muted = this.player?.attributes?.is_volume_muted;
    const hidden = !this.target || !hass?.states?.[id] || this.player?.state === "off";
    const disabled = hidden || hass.states[this.target]?.state !== "on" ||
      ["unknown", "unavailable", "off", "standby"].some(state =>
        state === hass.states[id].state || state === this.player?.state);
    const device = this.registry?.[id]?.device_id;
    if (this.launchState !== this.player || this.launchDevice !== device ||
        this.de !== de || this.disabled !== disabled) {
      this.launchState = this.player;
      this.launchDevice = device;
      this.updateApps(id, device, de, disabled);
    }
    if (this.de === de && this.muted === muted &&
        this.disabled === disabled && this.panel.hidden === hidden) return;
    this.de = de;
    this.muted = muted;
    this.disabled = disabled;
    this.panel.hidden = hidden;
    this.panel.setAttribute("aria-label", de ? "Fernbedienung" : "Remote control");
    this.buttons.forEach((button, index) => {
      const [command, , german, english] = KEYS[index];
      button.disabled = disabled;
      button.title = de ? german : english;
      button.setAttribute("aria-label", button.title);
      if (command === "MUTE") {
        if (typeof muted === "boolean") button.setAttribute("aria-pressed", String(muted));
        else button.removeAttribute("aria-pressed");
      }
    });
    if (disabled) this.message.textContent = "";
  }

  updateApps(id, device, de, disabled) {
    const attrs = this.player?.attributes;
    const list = attrs?.launchable_apps;
    const active = attrs?.hdmi_input ? null : attrs?.app_id;
    const apps = new Map();
    if (!disabled && Array.isArray(list)) {
      for (const app of list) {
        const pkg = app?.package;
        if (typeof pkg !== "string" || pkg.length > 255 || !PACKAGE.test(pkg) ||
            typeof app.name !== "string" || !app.name.trim() || apps.has(pkg)) continue;
        apps.set(pkg, app);
      }
    }
    // Keep focus and scroll position across playback and volume updates.
    const signature = JSON.stringify([id, device, de, [...apps.values()]]);
    if (signature !== this.appsKey) {
      this.appsKey = signature;
      this.heading.textContent = de ? "Installierte Apps" : "Installed apps";
      this.launcher.hidden = !apps.size;
      this.grid.replaceChildren(...Array.from(apps.values(), app => {
        const button = document.createElement("button");
        button.type = "button";
        button.title = app.name;
        button.setAttribute("aria-label", de ? app.name + " starten" : "Open " + app.name);
        const tile = document.createElement("span");
        tile.className = "tile";
        tile.setAttribute("aria-hidden", "true");
        const initials = () => {
          tile.textContent = app.name.trim().split(/\s+/).slice(0, 2)
            .map(word => Array.from(word)[0]).join("").toUpperCase();
        };
        if (typeof app.icon === "string" && APP_ICON.test(app.icon)) {
          const img = document.createElement("img");
          img.alt = "";
          img.loading = "lazy";
          img.onerror = initials;
          img.src = app.icon;
          tile.append(img);
        } else {
          initials();
        }
        const label = document.createElement("span");
        label.className = "caption";
        label.textContent = app.name;
        button.append(tile, label);
        button.value = app.package;
        button.onclick = () => this.launch(id, device, app.package, button);
        return button;
      }));
      this.grid.scrollTop = 0;
    }
    for (const button of this.grid.children) {
      button.setAttribute("aria-current", String(button.value === active));
    }
  }

  async launch(id, device, pkg, button) {
    this.refresh();
    const hass = this.native.hass;
    const live = hass?.states?.[id];
    const apps = live?.attributes?.launchable_apps;
    if (this.disabled || !this.isConnected || this.launcher.hidden ||
        !this.grid.contains(button) || !device || device !== hass?.entities?.[id]?.device_id ||
        hass.entities[id].platform !== DOMAIN ||
        this.playerId !== id || live?.entity_id !== id || !Array.isArray(apps) ||
        !apps.some(app => app?.package === pkg)) return;
    const now = Date.now();
    if ((this.pending && this.grid.contains(this.pending)) ||
        (this.lastButton === button && now - this.lastLaunch < 650)) return;
    this.lastButton = this.pending = button;
    this.lastLaunch = now;
    this.message.textContent = "";
    button.setAttribute("aria-busy", "true");
    try {
      await hass.callService("media_player", "select_source", {source: pkg}, {entity_id: id});
    } catch {
      if (this.grid.contains(button) && this.isConnected) {
        this.message.textContent = this.de ? "App konnte nicht gestartet werden." :
          "Could not launch this app.";
      }
    } finally {
      button.removeAttribute("aria-busy");
      if (this.pending === button) this.pending = null;
    }
  }

  async send(command) {
    this.refresh();
    if (this.disabled || !this.isConnected) return;
    const target = this.target;
    this.message.textContent = "";
    try {
      await this.native.hass.callService("remote", "send_command", {command: [command]},
        {entity_id: target});
    } catch {
      if (this.target === target && !this.disabled) {
        this.message.textContent = this.de ? "Taste konnte nicht gesendet werden." :
          "Could not send this key.";
      }
    }
  }
}

if (!customElements.get(TAG)) customElements.define(TAG, TVMoreInfo);

// The standard remote control uses a text-only list. Use HA's dropdown and
// menu items so keyboard navigation, popup placement and dismissal stay native.
const activityStyles = `
  :host, ha-dropdown, more-info-content { display: block; }
  [hidden] { display: none !important; }
  ha-dropdown::part(menu) { min-width: var(--activity-width); box-sizing: border-box; }
  button {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-height: 56px;
    padding: 8px 14px;
    text-align: start;
    border: 0;
    border-bottom: 1px solid var(--secondary-text-color);
    border-radius: var(--ha-border-radius-sm, 4px) var(--ha-border-radius-sm, 4px) 0 0;
    background: var(--input-fill-color, var(--secondary-background-color));
    color: var(--primary-text-color);
    font: inherit;
    cursor: pointer;
  }
  button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  button:disabled { opacity: .6; cursor: default; }
  button[aria-expanded=true] { border-color: var(--primary-color); }
  button[aria-busy=true] { cursor: progress; }
  button ha-icon { color: var(--secondary-text-color); --mdc-icon-size: 20px; }
  .field { flex: 1; min-width: 0; }
  .field span { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .label { font-size: 12px; line-height: 16px; color: var(--secondary-text-color); }
  .value { font-size: 16px; line-height: 22px; }
  img { width: 32px; height: 32px; border-radius: 8px; object-fit: contain; flex: none; }
  ha-dropdown-item { min-height: 44px; }
  ha-dropdown-item img { width: 26px; height: 26px; border-radius: 6px; }
  [role=status]:not(:empty) { margin-top: 8px; color: var(--error-color); }
`;

function activityLogo(icons, name) {
  const url = icons?.[name];
  if (typeof url !== "string" || !APP_ICON.test(url)) return;
  const img = document.createElement("img");
  img.alt = "";
  img.onerror = () => { img.hidden = true; };
  img.src = url;
  return img;
}

class TVActivities extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({mode: "open"});
    const style = document.createElement("style");
    style.textContent = activityStyles;
    root.append(style);
    if (!customElements.get("ha-dropdown") || !customElements.get("ha-dropdown-item")) {
      // Older HA versions can still render the original text-only selector.
      this.native = document.createElement("more-info-content");
      root.append(this.native);
      return;
    }
    this.menu = document.createElement("ha-dropdown");
    this.menu.placement = "bottom";
    this.trigger = document.createElement("button");
    this.trigger.type = "button";
    this.trigger.slot = "trigger";
    this.field = document.createElement("span");
    this.field.className = "field";
    this.label = document.createElement("span");
    this.label.className = "label";
    this.value = document.createElement("span");
    this.value.className = "value";
    this.field.append(this.label, this.value);
    this.arrow = document.createElement("ha-icon");
    this.arrow.setAttribute("icon", "mdi:menu-down");
    this.arrow.setAttribute("aria-hidden", "true");
    this.message = document.createElement("div");
    this.message.setAttribute("role", "status");
    this.menu.addEventListener("wa-show", () => {
      this.menu.style.setProperty("--activity-width", this.trigger.offsetWidth + "px");
    });
    this.menu.addEventListener("wa-select", event => {
      event.stopPropagation();
      this.select(event.detail?.item);
    });
    root.append(this.menu, this.message);
  }

  connectedCallback() {
    for (const key of ["hass", "stateObj", "entry", "editMode", "data"]) {
      if (Object.hasOwn(this, key)) {
        const value = this[key];
        delete this[key];
        this[key] = value;
      }
    }
  }

  set hass(value) {
    this.ha = value;
    if (this.native) this.native.hass = value;
    else this.refresh();
  }

  set entry(value) { if (this.native) this.native.entry = value; }
  set editMode(value) { if (this.native) this.native.editMode = value; }
  set data(value) { if (this.native) this.native.data = value; }

  set stateObj(value) {
    if (this.native) {
      const attributes = {...value?.attributes};
      delete attributes.custom_ui_more_info;
      this.native.stateObj = value && {...value, attributes};
      return;
    }
    this.remote = value;
    this.refresh();
  }

  refresh() {
    const id = this.remote?.entity_id;
    const live = this.ha?.states?.[id];
    const entity = this.ha?.entities?.[id];
    const attrs = this.remote?.attributes;
    const de = (this.ha?.language || "").startsWith("de");
    const label = this.ha?.localize?.("ui.dialogs.more_info_control.remote.activity") ||
      (de ? "Aktuelle Aktivität" : "Current activity");
    if (this.label.textContent !== label) this.label.textContent = label;
    const current = attrs?.current_activity || "";
    const available = id?.startsWith("remote.") && entity?.platform === DOMAIN && entity.device_id &&
      live?.entity_id === id && ["on", "off"].includes(live.state) &&
      ["on", "off"].includes(this.remote.state);
    if (id !== this.entityId || entity?.device_id !== this.device) {
      this.entityId = id;
      this.device = entity?.device_id;
      this.pending = null;
      this.message.textContent = "";
      this.trigger.removeAttribute("aria-busy");
      this.menu.open = false;
    }
    if (this.lastState !== this.remote || this.lastDevice !== this.device) {
      this.lastState = this.remote;
      this.lastDevice = this.device;
      const icons = attrs?.activity_icons;
      const names = Array.isArray(attrs?.activity_list)
        ? attrs.activity_list.filter(name => typeof name === "string" && name.trim()) : [];
      const key = JSON.stringify([id, this.device, names.map(name => [name, icons?.[name]])]);
      if (this.key !== key) {
        this.key = key;
        this.items = names.map(name => {
          const item = document.createElement("ha-dropdown-item");
          item.value = name;
          item.textContent = name;
          const img = activityLogo(icons, name);
          if (img) {
            img.slot = "icon";
            item.append(img);
          }
          return item;
        });
        this.menu.replaceChildren(this.trigger, ...this.items);
      }
      for (const item of this.items) item.selected = item.value === current;
      const url = current && icons?.[current];
      if (this.current !== current || this.url !== url) {
        this.current = current;
        this.url = url;
        const img = current && activityLogo(icons, current);
        this.trigger.replaceChildren(...(img ? [img] : []), this.field, this.arrow);
        this.message.textContent = "";
      }
    }
    const value = current || (de ? "Aktivität auswählen" : "Select activity");
    if (this.value.textContent !== value) this.value.textContent = value;
    this.menu.hidden = !this.items?.length && !current;
    this.trigger.disabled = !available || !this.items?.length;
    if (this.trigger.disabled) this.menu.open = false;
  }

  async select(item) {
    const id = this.entityId;
    const live = this.ha?.states?.[id];
    const entity = this.ha?.entities?.[id];
    const attrs = live?.attributes;
    const activity = item?.value;
    if (!this.isConnected || this.pending || this.trigger.disabled || !this.items?.includes(item) ||
        !id?.startsWith("remote.") || entity?.platform !== DOMAIN || !this.device ||
        entity.device_id !== this.device || live?.entity_id !== id ||
        !["on", "off"].includes(live.state) || !Array.isArray(attrs?.activity_list) ||
        !attrs.activity_list.includes(activity) || activity === attrs.current_activity) return;
    this.pending = item;
    this.trigger.setAttribute("aria-busy", "true");
    this.message.textContent = "";
    try {
      await this.ha.callService("remote", "turn_on", {entity_id: id, activity});
    } catch {
      if (this.pending === item && this.isConnected) {
        this.message.textContent = this.ha.language?.startsWith("de") ?
          "Aktivität konnte nicht gestartet werden." : "Could not start this activity.";
      }
    } finally {
      if (this.pending === item) {
        this.trigger.removeAttribute("aria-busy");
        this.pending = null;
      }
    }
  }
}

if (!customElements.get(ACTIVITY_TAG)) customElements.define(ACTIVITY_TAG, TVActivities);
