// Exercise the actual more-info module with HA's property assignment order.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

class Element {
  constructor(tag) {
    this.localName = tag;
    this.children = [];
    this.style = {setProperty(name, value) { this[name] = value; }};
    this.handlers = {};
    this.attrs = {};
    this.isConnected = true;
  }
  append(...children) { this.children.push(...children); }
  addEventListener(name, handler) { this.handlers[name] = handler; }
  replaceChildren(...children) { this.children = children; }
  contains(child) { return this.children.includes(child); }
  attachShadow() { return this.shadowRoot = new Element(); }
  setAttribute(name, value) { this.attrs[name] = value; }
  removeAttribute(name) { delete this.attrs[name]; }
  set src(value) { this.setAttribute("src", value); }
  get src() { return this.attrs.src; }
}

const tag = "wohnzimmer-adb-more-info";
const file = path.resolve(__dirname, "../custom_components/wohnzimmer_adb/remote.js");
const activityTag = "wohnzimmer-adb-activities";
let Dialog, ActivityDialog;
let nativeDropdown = true;
vm.runInNewContext(fs.readFileSync(file, "utf8"), {
  HTMLElement: Element,
  document: {createElement: tag => new Element(tag)},
  customElements: {
    get(name) { return nativeDropdown && ["ha-dropdown", "ha-dropdown-item"].includes(name); },
    define(name, cls) {
      if (name === activityTag) ActivityDialog = cls;
      else { assert.equal(name, tag); Dialog = cls; }
    }
  }
}, {filename: file});

const player = "media_player.test";
const remote = "remote.custom_name";
const row = (entity_id, device_id, platform = "wohnzimmer_adb") =>
  ({entity_id, device_id, platform});
function fixture() {
  const view = new Dialog();
  const calls = [];
  const hass = {
    language: "de",
    entities: {
      [player]: row(player, "tv"),
      [remote]: row(remote, "tv"),
      "remote.test": row("remote.test", "different"),
      "remote.external": row("remote.external", "tv", "other"),
    },
    states: {
      [player]: Object.freeze({entity_id: player, state: "playing", attributes: Object.freeze({
        custom_ui_more_info: tag, media_title: "Movie", is_volume_muted: false,
      })}),
      [remote]: {state: "on"},
    },
    callService: async (...args) => { calls.push(JSON.parse(JSON.stringify(args))); }
  };
  Object.assign(view, {hass, stateObj: hass.states[player], entry: hass.entities[player],
    editMode: false, data: {example: true}});
  view.connectedCallback();
  return {view, hass, calls};
}

function activities() {
  const {hass, calls} = fixture();
  const view = new ActivityDialog();
  const update = (current = "Luma Dock", state = "on", id = remote) => {
    hass.states[id] = Object.freeze({entity_id: id, state, attributes: Object.freeze({
      custom_ui_more_info: activityTag, current_activity: current, supported_features: 4,
      activity_list: ["Luma Dock", "YouTube", "Other", "Invalid", "<b>TV</b>"],
      activity_icons: {
        "Luma Dock": "/wohnzimmer_adb/app-icons-v1/luma-dock.png",
        YouTube: "/wohnzimmer_adb/app-icons-v1/youtube.png",
        Invalid: "https://example.invalid/icon.png",
        "<b>TV</b>": "/wohnzimmer_adb/app-icons-v1/../file.png"
      }
    })});
    view.hass = hass;
    view.stateObj = hass.states[id];
  };
  update();
  view.connectedCallback();
  return {view, hass, calls, update};
}

test("remote shows the local logo in its trigger and menu without changing activity values", () => {
  const {view, update, hass} = activities();
  assert.equal(view.label.textContent, "Aktuelle Aktivität");
  assert.equal(view.value.textContent, "Luma Dock");
  assert.equal(view.trigger.children[0].src, "/wohnzimmer_adb/app-icons-v1/luma-dock.png");
  const [first, second, other, invalid, text] = view.items;
  assert.equal(first.selected, true);
  assert.equal(second.selected, false);
  assert.equal(second.children[0].slot, "icon");
  assert.equal(second.children[0].src, "/wohnzimmer_adb/app-icons-v1/youtube.png");
  assert.equal(text.textContent, "<b>TV</b>");
  for (const plain of [other, invalid, text]) assert.equal(plain.children.length, 0);
  view.trigger.offsetWidth = 390;
  view.menu.handlers["wa-show"]();
  assert.equal(view.menu.style["--activity-width"], "390px");
  update("YouTube");
  assert.equal(view.items[1], second);
  assert.equal(view.trigger.children[0].src, second.children[0].src);
  assert.equal(first.selected, false);
  assert.equal(second.selected, true);
  second.children[0].onerror();
  assert.equal(second.children[0].hidden, true);
  assert.equal(second.textContent, "YouTube");
  update("Other");
  assert.equal(view.trigger.children[0], view.field);
  assert.equal(view.value.textContent, "Other");
  update("", "off");
  assert.equal(view.trigger.disabled, false);
  view.hass = {...hass, language:"en"};
  assert.equal(view.label.textContent, "Current activity");
  assert.equal(view.value.textContent, "Select activity");
});

test("changing an activity targets its own remote once and ignores stale selections", async () => {
  const {view, update, hass, calls} = activities();
  const [current, item] = view.items;
  await view.select(current);
  await view.select({value:"YouTube"});
  view.menu.handlers["wa-select"]({stopPropagation() {}, detail: {item}});
  await view.select(item);
  assert.deepEqual(calls, [["remote", "turn_on", {entity_id: remote, activity: "YouTube"}]]);
  update("Other", "unavailable");
  await view.select(item);
  update("Other", "on", "remote.test");
  await view.select(item);
  const next = view.items[1];
  hass.states["remote.test"] = {entity_id:"remote.test", state:"on", attributes:{activity_list:[]}};
  await view.select(next);
  update("Other", "on", "remote.test");
  view.isConnected = false;
  await view.select(next);
  assert.equal(calls.length, 1);
  view.isConnected = true;
  await view.select(next);
  assert.deepEqual(calls[1], ["remote", "turn_on", {entity_id:"remote.test", activity:"YouTube"}]);
  hass.callService = async () => { throw Error("offline"); };
  await view.select(next);
  assert.match(view.message.textContent, /nicht gestartet/);
});

test("older frontends get the original activity selector without recursion", () => {
  nativeDropdown = false;
  try {
    const {view, hass} = activities();
    assert.equal(view.native.hass, hass);
    assert.equal(view.native.stateObj.attributes.supported_features, 4);
    assert.equal(view.native.stateObj.attributes.activity_list[1], "YouTube");
    assert.equal(view.native.stateObj.attributes.custom_ui_more_info, undefined);
    assert.equal(hass.states[remote].attributes.custom_ui_more_info, activityTag);
  } finally { nativeDropdown = true; }
});

test("native player receives current properties without recursion or state mutation", () => {
  const {view, hass} = fixture();
  const inner = view.native;
  assert.equal(inner.localName, "more-info-content");
  assert.equal(inner.hass, hass);
  assert.equal(inner.entry, hass.entities[player]);
  assert.equal(inner.data.example, true);
  assert.equal(inner.editMode, false);
  assert.equal("custom_ui_more_info" in inner.stateObj.attributes, false);
  assert.equal(inner.stateObj.attributes.media_title, "Movie");
  assert.equal(hass.states[player].attributes.custom_ui_more_info, tag);
  assert.equal(view.panel.hidden, false);
  assert.equal(view.buttons[0].attrs["aria-label"], "Zurück");
  view.hass = {...hass, language: "en"};
  assert.equal(view.buttons[0].attrs["aria-label"], "Back");
  const updated = {...hass.states[player], attributes: {is_volume_muted: true}};
  view.stateObj = updated;
  assert.equal(view.native, inner);
  assert.equal(inner.stateObj.attributes.is_volume_muted, true);
  assert.equal(view.buttons[9].attrs["aria-pressed"], "true");
});

test("each key targets the integration's own remote after renaming", async () => {
  const {view, calls} = fixture();
  const keys = ["BACK", "HOME", "MENU", "UP", "LEFT", "CENTER", "RIGHT", "DOWN",
    "VOLUME_UP", "MUTE", "VOLUME_DOWN"];
  assert.equal(view.buttons.length, keys.length);
  for (const button of view.buttons) {
    assert.equal(button.disabled, false);
    assert.ok(button.attrs["aria-label"]);
    await button.onclick();
  }
  assert.deepEqual(calls, keys.map(key =>
    ["remote", "send_command", {command: [key]}, {entity_id: remote}]));
});

const netflix = {
  package: "com.netflix.ninja", name: "Netflix", icon: "/wohnzimmer_adb/app-icons-v1/netflix.png"
};
const fire = {
  package: "com.amazon.tv.launcher", name: "Fire TV", icon: "/wohnzimmer_adb/app-icons-v1/fire-tv.png"
};
function setApps(view, hass, list, extra = {}, state = "on", id = player) {
  hass.states[id] = {entity_id: id, state, attributes: {
    custom_ui_more_info: tag, launchable_apps: list, app_id: fire.package, ...extra
  }};
  view.hass = hass;
  view.stateObj = hass.states[id];
}

test("installed app grid tracks the selected TV and launches a package once", async () => {
  const {view, hass, calls} = fixture();
  assert.equal(view.launcher.hidden, true);
  setApps(view, hass, [fire, netflix]);
  assert.equal(view.launcher.hidden, false);
  assert.equal(view.heading.textContent, "Installierte Apps");
  const [home, button] = view.grid.children;
  assert.equal(home.children[0].children[0].src, fire.icon);
  assert.equal(home.attrs["aria-current"], "true");
  assert.equal(button.attrs["aria-current"], "false");
  assert.equal(button.attrs["aria-label"], "Netflix starten");
  await Promise.all([button.onclick(), button.onclick()]);
  await button.onclick();
  assert.deepEqual(calls, [
    ["media_player", "select_source", {source: netflix.package}, {entity_id: player}]
  ]);
  view.grid.scrollTop = 90;
  setApps(view, hass, [fire, netflix], {app_id: netflix.package});
  assert.equal(view.grid.children[1], button);
  assert.equal(button.attrs["aria-current"], "true");
  assert.equal(view.grid.scrollTop, 90);
  setApps(view, hass, [fire, netflix], {hdmi_input: "HDMI 1"});
  assert.ok(view.grid.children.every(b => b.attrs["aria-current"] === "false"));
  view.hass = {...hass, language: "en"};
  assert.equal(view.grid.children[0].attrs["aria-label"], "Open Fire TV");
});

test("installed apps are safe text with local icons or initials", () => {
  const {view, hass} = fixture();
  setApps(view, hass, [null, {}, {...fire, package: "x.tv;whoami"}, {...netflix, name: ""},
    {name: "My App", package: "tv.my.app", icon: "https://example.invalid/a.png"},
    {name: "<b>TV</b>", package: "tv.other", icon: "/wohnzimmer_adb/app-icons-v1/../file.png"},
    fire, fire]);
  assert.equal(view.grid.children.length, 3);
  const [first, second, third] = view.grid.children;
  assert.equal(first.children[0].textContent, "MA");
  assert.equal(first.children[0].children.length, 0);
  assert.equal(second.children[1].textContent, "<b>TV</b>");
  assert.equal(second.children[0].children.length, 0);
  third.children[0].children[0].onerror();
  assert.equal(third.children[0].textContent, "FT");
});

test("stale, unavailable and disconnected buttons cannot launch an app", async () => {
  const {view, hass, calls} = fixture();
  for (const state of ["off", "unknown", "unavailable"]) {
    setApps(view, hass, [netflix]);
    const old = view.grid.children[0];
    setApps(view, hass, [netflix], {}, state);
    await old.onclick();
    assert.equal(view.launcher.hidden, true);
  }
  setApps(view, hass, [netflix]);
  const old = view.grid.children[0];
  // The live list may have changed before the popup receives a new stateObj.
  hass.states[player] = {entity_id: player, state: "on", attributes: {launchable_apps: [fire]}};
  await old.onclick();
  setApps(view, hass, [netflix]);
  view.isConnected = false;
  await view.grid.children[0].onclick();
  view.isConnected = true;
  const other = "media_player.second";
  hass.entities = {...hass.entities, [other]: row(other, "different")};
  hass.states["remote.test"] = {state: "on"};
  setApps(view, hass, [netflix], {}, "on", other);
  await old.onclick();
  assert.deepEqual(calls, []);
  await view.grid.children[0].onclick();
  assert.deepEqual(calls[0], ["media_player", "select_source",
    {source: netflix.package}, {entity_id: other}]);
});

test("app errors are shown only on the originating TV", async () => {
  const {view, hass} = fixture();
  setApps(view, hass, [fire, netflix]);
  hass.callService = async () => { throw Error("offline"); };
  await view.grid.children[0].onclick();
  assert.match(view.message.textContent, /nicht gestartet/);
  let fail;
  hass.callService = () => new Promise((resolve, reject) => { fail = reject; });
  const launch = view.grid.children[1].onclick();
  assert.equal(view.grid.children[1].attrs["aria-busy"], "true");
  setApps(view, hass, []);
  fail(Error("offline"));
  await launch;
  assert.equal(view.message.textContent, "");
});

test("the app badge complements real artwork without repeating the logo", () => {
  const {view, hass} = fixture();
  const base = "/wohnzimmer_adb/app-icons-v1/";
  const update = (attributes, state = "playing") => {
    view.stateObj = {...hass.states[player], state, attributes};
  };
  const cover = "/api/media_player_proxy/media_player.test";
  const live = {app_icon: base + "itv.png", app_name: "iTV", entity_picture: cover,
    artwork_type: "programme"};
  update(live);
  assert.equal(view.native.stateObj.attributes.entity_picture, cover);
  assert.equal(view.logo.src, live.app_icon);
  assert.equal(view.appName.textContent, "iTV");
  assert.equal(view.app.hidden, false);
  update({app_icon: base + "google-tv.png", entity_picture: base + "google-tv.png",
    app_name: "Google TV", artwork_type: "app_icon"}, "on");
  assert.equal(view.app.hidden, true);
  assert.equal(view.native.stateObj.attributes.entity_picture, base + "google-tv.png");
  assert.equal(view.logo.src, undefined);
  for (const bad of [{hdmi_input: "HDMI 1"}, {app_icon: "https://example.invalid/x.png"},
    {app_icon: base + "../x.png"}, {app_icon: null}]) {
    update(live);
    update({...live, ...bad});
    assert.equal(view.app.hidden, true);
    assert.equal(view.logo.src, undefined);
  }
  update(live);
  update(live, "off");
  assert.equal(view.app.hidden, true);
});

test("no accidental commands with a missing, ambiguous or unavailable target", async () => {
  const {view, hass, calls} = fixture();
  const click = () => view.buttons[5].onclick();
  for (const state of ["off", "unknown", "unavailable"]) {
    hass.states[remote].state = state;
    await click();
    assert.equal(view.buttons[5].disabled, true);
  }
  hass.states[remote].state = "on";
  view.hass = {...hass, entities: {...hass.entities, "remote.duplicate": row("remote.duplicate", "tv")}};
  await click();
  assert.equal(view.panel.hidden, true);
  view.hass = {...hass, entities: {[player]: row(player, "tv")}};
  await click();
  view.hass = {...hass, entities: {...hass.entities, [player]: row(player, "tv", "other")}};
  await click();
  view.hass = hass;
  view.isConnected = false;
  await click();
  assert.deepEqual(calls, []);
});

test("another TV reuses the dialog safely and failed service calls are visible", async () => {
  const {view, hass, calls} = fixture();
  const second = "media_player.second";
  hass.states[second] = {entity_id: second, state: "idle", attributes: {}};
  hass.states["remote.test"] = {state: "on"};
  view.hass = {...hass, entities: {...hass.entities, [second]: row(second, "different")}};
  view.stateObj = hass.states[second];
  await view.buttons[5].onclick();
  assert.deepEqual(calls[0][3], {entity_id: "remote.test"});
  view.hass = {...view.native.hass, callService: async () => { throw Error("offline"); }};
  await view.buttons[5].onclick();
  assert.match(view.message.textContent, /nicht gesendet/);
  view.stateObj = {...hass.states[second], state: "off"};
  assert.equal(view.panel.hidden, true);
  assert.equal(view.message.textContent, "");
});
