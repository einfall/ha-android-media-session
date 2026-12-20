// Home Assistant loads this module once. Only our players opt into this dialog.
const TAG = "wohnzimmer-adb-more-info";
const DOMAIN = "wohnzimmer_adb";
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
    root.append(style, this.native, this.app, this.panel, this.message);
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
      typeof icon === "string" && /^\/wohnzimmer_adb\/app-icons-v1\/[a-z0-9-]+\.png$/.test(icon);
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
      ["unknown", "unavailable", "off"].includes(hass.states[id].state);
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
