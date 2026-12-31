'use strict';
// Mock the browser integration (no network, no game input, no GUI).
const { readFileSync } = require('node:fs');
const { runInNewContext } = require('node:vm');
const assert = require('node:assert/strict');
const script = readFileSync(require('node:path').join(__dirname, 'bridge.js'), 'utf8');
const notifications = [], outbound = [];
class FakeWebSocket {
  static OPEN = 1;
  constructor(url) {
    this.url = url;
    this.readyState = 1;
    this.callbacks = new Map();
  }
  addEventListener(name, callback) { this.callbacks.set(name, callback); }
  trigger(name, data) { this.callbacks.get(name)?.(data); }
  send(data) { outbound.push(JSON.parse(data)); }
}
function createContext(origin) {
  const events = {};
  const win = {
    WebSocket: FakeWebSocket,
    webkit: { messageHandlers: { aptnative: {postMessage: (msg) => notifications.push(msg)} } },
    addEventListener: (key, fn) => {events[key] = fn}
  };
  return {
    ctx: {
      window: win, location: {origin}, document: {readyState:'loading',addEventListener:()=>{}},
      setInterval:()=>1,clearInterval:()=>{}, JSON, EventTarget
    },
    win, events
  };
}
const local = createContext('http://127.0.0.1:8585');
runInNewContext(script, local.ctx);
assert.deepEqual(notifications,['booted']);
const socket = new local.win.WebSocket('ws://127.0.0.1:8585/events');
socket.trigger('open');
assert.deepEqual(notifications,['booted','connected']);
assert.deepEqual(outbound[0],{name:'CLIENT->MAIN::used-recently',payload:{isOverlay:false}});
socket.trigger('message',{data:JSON.stringify({name:'MAIN->CLIENT::item-text',payload:{target:'price-check'}})});
assert.equal(notifications.at(-1),'show');
socket.trigger('message',{data:JSON.stringify({name:'MAIN->CLIENT::item-text',payload:{target:'item-check'}})});
assert.equal(notifications.filter(x=>x==='show').length,2);
socket.trigger('message',{data:JSON.stringify({name:'MAIN->CLIENT::item-text',payload:{target:'open-wiki'}})});
socket.trigger('message',{data:'invalid'});
assert.equal(notifications.filter(x=>x==='show').length,2);
new local.win.WebSocket('ws://127.0.0.1:8584/events').trigger('message',{data:JSON.stringify({name:'MAIN->CLIENT::item-text',payload:{target:'price-check'}})});
assert.equal(notifications.filter(x=>x==='show').length,2);
const foreign = createContext('http://127.0.0.1:8584');
runInNewContext(script, foreign.ctx);
assert.equal(foreign.win.WebSocket,FakeWebSocket);
local.events.keydown({key:'Escape',preventDefault:()=>{}});
assert.equal(notifications.at(-1),'hide');
console.log('APT bridge protocol, backend isolation, active client claim and Esc dismissal: PASS');
