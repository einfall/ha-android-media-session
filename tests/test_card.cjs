// Run with node --test tests/test_card.cjs. No browser, network or live HA instance.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
require("./test_popup.cjs");

// Model only DOM operations used by this card. Reject HTML writes on dynamic nodes.
class Element {
  constructor() {
    this.dataset = {};
    this.style = {};
    this.attributes = {};
    this.children = [];
    this.classList = {toggle() {}, add() {}, remove() {}};
  }
  set innerHTML(_) { throw Error("Unexpected HTML outside static template"); }
  attachShadow() { return this.root = new Root(); }
  getRootNode() { return this.root; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return name === "src" ? this.src : this.attributes[name]; }
  removeAttribute(name) { delete this[name]; }
  click() { if (!this.disabled) this.onclick(); }
}
class Root extends Element {
  set innerHTML(markup) {
    this.nodes = [...markup.matchAll(/<\w+ [^>]*(?:id|data-key)="[^"]+"[^>]*>/g)].map(([tag]) => {
      const el = new Element();
      el.root = this;
      el.id = tag.match(/\bid="([^"]+)"/)?.[1];
      el.dataset.key = tag.match(/data-key="([^"]+)"/)?.[1];
      el.hidden = /\bhidden\b/.test(tag);
      return el;
    });
  }
  querySelectorAll(selector) { return this.nodes.filter(n => selector === "[id]" ? n.id : n.dataset.key); }
  addEventListener(name, callback) { this[name] = callback; }
}
let Card;
const file = path.resolve(__dirname, "../www/wohnzimmer-tv.js");
vm.runInNewContext(fs.readFileSync(file, "utf8"), {
  HTMLElement: Element,
  window: {},
  customElements: { get() {}, define(tag, cls) { assert.equal(tag, "wohnzimmer-tv"); Card = cls; } },
  document: { createElement: () => new Element() },
  Option: class { constructor(label, value) { this.label = label; this.value = value; } },
  setTimeout, clearTimeout, clearInterval, performance
}, {filename: file});

const config = {
  entity: "media_player.test", remote: "remote.test",
  inputs: ["HDMI 1", "HDMI 2"], apps: {"iTV": "com.welove.itv"}
};
const picture = "/api/media_player_proxy/media_player.test?cache=example";
const hdmi = {
  hdmi_input: "HDMI 1", hdmi_device: "PlayStation 5", hdmi_power: "on",
  hdmi_audio_device: "Sonos Arc", arc_established: true, earc_enabled: true,
  hdmi_ports: {
    1: {name: "PlayStation 5", active: true, power: "on", cec_capable: true},
    2: {name: "Sonos Arc", active: false, power: "standby", arc_capable: true},
    3: {name: null, active: false, power: "unknown"}
  },
  artwork_type: "hdmi_logo", entity_picture: picture
};
function fixture() {
  const card = new Card(), calls = [];
  const ha = {states: {}, callService(domain, service, data) { calls.push([domain, service, {...data}]); }};
  card.setConfig(config);
  card.hass = ha;
  const update = (attributes, state = "on", remote = "on") => {
    ha.states[config.entity] = {state, attributes};
    ha.states[config.remote] = {state: remote};
    card.hass = ha;
  };
  return {card, u: card.ui, calls, update};
}

test("HDMI shows the selected device, port, logo and established audio channel", () => {
  const {u, update} = fixture();
  update({...hdmi, session_state: "playing", media_position: 33, session_subtitle: "Old session"});
  assert.equal(u.title.textContent, "PlayStation 5");
  assert.equal(u.sub.textContent, "HDMI 1");
  assert.equal(u.state.textContent, "Ein");
  assert.equal(u.time.hidden, true);
  assert.equal(u.audioText.textContent, "Sonos Arc · ARC aktiv");
  assert.equal(u.sources.value, "HDMI 1");
  assert.equal(u.artwork.src, picture);
  assert.equal(u.artwork.dataset.mode, "hdmi_logo");
  u.artwork.onload();
  assert.equal(u.artwork.hidden, false);
  u.more.click();
  assert.equal(u.extra.hidden, false);
  assert.equal(u.ports.children.length, 3);
  const [first, second, third] = u.ports.children;
  assert.equal(first.attributes["aria-current"], "true");
  assert.equal(second.attributes["aria-current"], undefined);
  assert.deepEqual(second.children.map(el => el.textContent), ["HDMI 2 · ARC", "Sonos Arc", "Standby"]);
  assert.deepEqual(third.children.map(el => el.textContent), ["HDMI 3", "–", "Unbekannt"]);
  assert.match(u.meta.textContent, /eARC-Einstellung · Ein/);
  assert.doesNotMatch(u.meta.textContent, /eARC aktiv/);
});

test("Power transitions come from the selected input and eARC settings do not imply established ARC", () => {
  const {u, update} = fixture();
  for (const [power, label] of Object.entries({
    turning_on: "Startet", turning_off: "Schaltet aus", standby: "Standby", unknown: "Unbekannt"
  })) {
    update({...hdmi, hdmi_power: power, arc_established: false});
    assert.equal(u.state.textContent, label);
    assert.equal(u.audioText.textContent, "Sonos Arc · ARC inaktiv");
  }
  update({hdmi_input: "HDMI 1", hdmi_ports: hdmi.hdmi_ports, earc_enabled: true});
  assert.equal(u.title.textContent, "PlayStation 5");
  assert.equal(u.state.textContent, "Ein");
  assert.equal(u.audio.hidden, true);
  assert.doesNotMatch(u.meta.textContent, /ARC aktiv/);
  update({hdmi_input: "HDMI 2", hdmi_ports: hdmi.hdmi_ports, media_title: "Stale title"});
  assert.equal(u.title.textContent, "HDMI 2");
  assert.equal(u.state.textContent, "Unbekannt");
  assert.equal(u.ports.children.some(p => p.attributes["aria-current"]), false);
});

test("An app replaces HDMI details and artwork without losing session or Luma data", () => {
  const {u, update} = fixture();
  update(hdmi);
  update({app_name: "Luma Dock", media_title: "Luma Dock", session_subtitle: "Live-Hintergrund",
    session_package: "com.gathin.tvhome", session_state: "none", entity_picture: picture, artwork_type: "wallpaper"});
  assert.equal(u.title.textContent, "Luma Dock");
  assert.equal(u.sub.textContent, "Live-Hintergrund");
  assert.equal(u.artwork.dataset.mode, "wallpaper");
  assert.equal(u.artwork.src, picture);
  assert.equal(u.ports.hidden, true);
  assert.equal(u.audio.hidden, true);
  assert.equal(u.sources.value, "");
  update({app_name: "iTV", media_title: "Film", session_state: "paused", media_position: 145,
    media_duration: 3700, volume_level: 0.14, entity_picture: picture, artwork_type: "poster"});
  assert.equal(u.app.textContent, "iTV");
  assert.equal(u.title.textContent, "Film");
  assert.equal(u.state.textContent, "Pausiert");
  assert.equal(u.elapsed.textContent, "02:25");
  assert.equal(u.duration.textContent, "1:01:40");
  assert.equal(u.level.textContent, "14 %");
  assert.equal(u.artwork.dataset.mode, "poster");
  update({...hdmi, hdmi_input: undefined, app_name: "YouTube", media_title: "Video"});
  assert.equal(u.title.textContent, "Video");
  assert.equal(u.artwork.src, undefined);
});

test("active app icon sits beside real artwork or replaces duplicate fallback artwork", () => {
  const {u, update} = fixture();
  const base = "/wohnzimmer_adb/app-icons-v1/";
  update({app_name: "Netflix", app_icon: base + "netflix.png", media_title: "Movie",
    entity_picture: picture, artwork_type: "poster"});
  u.appIcon.onload();
  u.artwork.onload();
  assert.equal(u.appIcon.src, base + "netflix.png");
  assert.equal(u.appIcon.hidden, false);
  assert.equal(u.artwork.src, picture);
  assert.equal(u.artwork.hidden, false);
  assert.equal(u.app.textContent, "Netflix");
  assert.equal(u.title.textContent, "Movie");

  const home = {app_name: "Google TV", app_icon: base + "google-tv.png",
    artwork_type: "app_icon", entity_picture: picture};
  update(home);
  assert.equal(u.appIcon.hidden, true);
  assert.equal(u.appIcon.src, home.app_icon);
  u.appIcon.onload();
  assert.equal(u.appIcon.hidden, false);
  assert.equal(u.artwork.src, undefined);
  assert.equal(u.artwork.hidden, true);
  assert.equal(u.title.textContent, "Google TV");
  update(home);
  assert.equal(u.appIcon.hidden, false);
  u.appIcon.onerror();
  assert.equal(u.appIcon.hidden, true);
});

test("icon paths are local only and stale icons clear on HDMI, standby and disconnect", () => {
  const {u, update} = fixture();
  const base = "/wohnzimmer_adb/app-icons-v1/";
  const app = {app_name: "YouTube", app_icon: base + "youtube.png"};
  const clear = (attributes, state) => {
    update(app);
    u.appIcon.onload();
    assert.equal(u.appIcon.hidden, false);
    update(attributes, state);
    u.appIcon.onload();
    assert.equal(u.appIcon.hidden, true);
    assert.equal(u.appIcon.src, undefined);
  };
  for (const app_icon of ["https://example.invalid/logo.png", "//example.invalid/logo.png",
    base + "../logo.png", base + "logo.svg", base + "logo.png?track", undefined]) {
    clear({...app, app_icon});
  }
  for (const state of ["off", "standby", "unknown", "unavailable"]) clear(app, state);
  clear({...app, ...hdmi});
  assert.equal(u.artwork.src, picture);
});

const launchable = [
  {package:"com.netflix.ninja", name:"Netflix", icon:"/wohnzimmer_adb/app-icons-v1/netflix.png"},
  {package:"com.welove.itv", name:"iTV", icon:"/wohnzimmer_adb/app-icons-v1/itv.png"},
  {package:"com.amazon.tv.launcher", name:"Fire TV", icon:"/wohnzimmer_adb/app-icons-v1/fire-tv.png"}
];

test("installed app tiles merge favorites by package, retain custom labels and launch the selected player", async () => {
  const {card, u, calls, update} = fixture();
  card.setConfig({...config, apps:{"Favorit":"com.welove.itv", "Nicht vorhanden":"org.test.absent",
    "Fire":"Fire TV", "Doppelt":"com.amazon.tv.launcher"}});
  const attrs = {launchable_apps:[...launchable,launchable[0]], app_id:"com.amazon.tv.launcher"};
  update(attrs);
  assert.equal(u.launcher.hidden, false);
  assert.equal(u.appsToggle.hidden, true);
  assert.deepEqual(u.apps.children.map(el => el.title), ["Favorit","Fire","Netflix"]);
  const [, fire, netflix] = u.apps.children;
  assert.equal(fire.attributes["aria-current"], "true");
  assert.equal(fire.children[1].src, launchable[2].icon);
  fire.children[1].onload();
  assert.ok(fire.children[0].hidden && !fire.children[1].hidden);
  await netflix.onclick();
  assert.deepEqual(calls, [["media_player","select_source",{entity_id:config.entity,source:"com.netflix.ninja"}]]);
  update({...attrs, ...hdmi});
  assert.equal(u.apps.children[1], fire);
  assert.equal(fire.attributes["aria-current"], "false");
  update({launchable_apps:[]});
  assert.equal(u.launcher.hidden, true);
  assert.equal(u.apps.children.length, 0);
  await fire.onclick();
  assert.equal(calls.length, 1);
});

test("launch grid refuses unsafe packages and external icons, keeps names as text and falls back to initials", () => {
  const {u, update} = fixture();
  const unsafe = '<img src=x onerror="alert(1)">';
  update({launchable_apps:[
    {package:"a.b;cmd",name:"invalid"}, null, {package:"!com.netflix.ninja"},
    {package:"org.test.one", name:"First App", icon:"https://example.invalid/x.png"},
    {package:"org.test.two", name:unsafe, icon:"/wohnzimmer_adb/app-icons-v1/../file.png"},
    {package:"org.test.three", name:"TV", icon:null},
    launchable[0]
  ]});
  const [first, second, third, netflix] = u.apps.children;
  assert.equal(u.apps.children.length, 4);
  assert.equal(first.children.length, 2);
  assert.equal(first.children[0].textContent, "FA");
  assert.equal(second.children.length, 2);
  assert.equal(second.children[1].textContent, unsafe);
  assert.equal(third.children[0].textContent, "T");
  netflix.children[1].onerror();
  assert.equal(netflix.children[0].hidden, false);
  assert.equal(netflix.children[1].hidden, true);
});

test("long lists expand on demand, survive state updates and do not launch from disabled or stale tiles", async () => {
  const {card, u, calls, update} = fixture();
  const attrs = {launchable_apps:Array.from({length:15}, (_,i) => ({package:"org.test.a"+i, name:"App "+i}))};
  update(attrs);
  const last = u.apps.children[14];
  assert.equal(u.appsToggle.hidden, false);
  assert.equal(u.apps.children.filter(b => !b.hidden).length, 6);
  await last.onclick();
  assert.equal(calls.length, 0);
  u.appsToggle.click();
  assert.equal(u.appsToggle.attributes["aria-expanded"], "true");
  update({...attrs,app_id:"org.test.a14"});
  assert.equal(last.hidden, false);
  assert.equal(last.attributes["aria-current"], "true");
  const pending = last.onclick();
  await last.onclick();
  await pending;
  assert.equal(calls.length, 1);
  assert.equal(calls[0][2].source, "org.test.a14");
  for (const state of ["off","standby","unavailable","unknown"]) {
    update(attrs, state);
    assert.ok(last.disabled);
    await last.onclick();
  }
  update(attrs);
  card.setConfig({...config, entity:"media_player.other"});
  await last.onclick();
  assert.equal(calls.length, 1);
});

test("CEC strings stay plain text, malformed ports and external image URLs are ignored", () => {
  const {u, update} = fixture();
  const name = '<img src=x onerror="alert(1)">';
  update({...hdmi, hdmi_device: name, hdmi_audio_device: name, entity_picture: "https://example.invalid/logo",
    hdmi_ports: {1: {name, active: true}, 2: null, "4x": {name}}});
  assert.equal(u.title.textContent, name);
  assert.equal(u.ports.children.length, 1);
  assert.equal(u.ports.children[0].children[1].textContent, name);
  assert.equal(u.audioText.textContent, name + " · ARC aktiv");
  assert.equal(u.artwork.src, undefined);
});

test("Remote commands, shortcuts, keyboard and source selector target the configured entities only", () => {
  const {card, u, calls, update} = fixture();
  assert.ok(u.power.disabled);
  update({}, "off", "off");
  assert.ok(card.keys.every(b => b.disabled));
  u.power.click();
  assert.deepEqual(calls.pop(), ["media_player","toggle",{entity_id:config.entity}]);
  update(hdmi);
  assert.equal(new Set(card.keys.map(k => k.dataset.key)).size, 35);
  for (const b of card.keys) {
    b.click();
    assert.deepEqual(calls.pop(), ["remote","send_command",{entity_id:config.remote,command:b.dataset.key}]);
  }
  u.apps.children[0].click();
  assert.deepEqual(calls.pop(), ["media_player","select_source",{entity_id:config.entity,source:"com.welove.itv"}]);
  u.sources.value = "HDMI 2";
  u.sources.onchange();
  assert.deepEqual(calls.pop(), ["media_player","select_source",{entity_id:config.entity,source:"HDMI 2"}]);
  card.root.keydown({key:"ArrowRight",target:{},preventDefault(){},stopPropagation(){}});
  assert.equal(calls.pop()[2].command, "RIGHT");
  update(hdmi,"unavailable","unavailable");
  assert.ok(card.keys.every(b => b.disabled));
  assert.ok(u.power.disabled && u.audio.hidden && u.ports.hidden && u.artwork.hidden);
  assert.equal(u.title.textContent, "TV nicht erreichbar");
  assert.equal(calls.length, 0);
});
