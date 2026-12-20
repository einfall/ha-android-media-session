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
    this.style = {};
    this.attrs = {};
    this.isConnected = true;
  }
  append(...children) { this.children.push(...children); }
  attachShadow() { return this.shadowRoot = new Element(); }
  setAttribute(name, value) { this.attrs[name] = value; }
  removeAttribute(name) { delete this.attrs[name]; }
  set src(value) { this.setAttribute("src", value); }
  get src() { return this.attrs.src; }
}

const tag = "wohnzimmer-adb-more-info";
const file = path.resolve(__dirname, "../custom_components/wohnzimmer_adb/remote.js");
let Dialog;
vm.runInNewContext(fs.readFileSync(file, "utf8"), {
  HTMLElement: Element,
  document: {createElement: tag => new Element(tag)},
  customElements: { get() {}, define(name, cls) { assert.equal(name, tag); Dialog = cls; } }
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
