(() => {
  'use strict';
  if (location.origin !== 'http://127.0.0.1:8585') return;
  const notify = (kind) => window.webkit.messageHandlers.aptnative.postMessage(kind);
  // APT's error dialog uses an Electron-only <webview>, even in browser
  // mode. Vue creates it and assigns .src on nextTick after a real click.
  // Route only that user-requested official PoE URL to the default browser.
  let lastTrustedClick = -Infinity;
  const tradeHosts = new Set(['www.pathofexile.com', 'ru.pathofexile.com', 'pathofexile.tw', 'poe.kakaogames.com']);
  const createElement = document.createElement.bind(document);
  document.createElement = function(name, ...args) {
    const element = createElement(name, ...args);
    if (String(name).toLowerCase() !== 'webview') return element;
    let src = '';
    Object.defineProperty(element, 'src', {
      configurable: true,
      get: () => src,
      set: (value) => {
        src = String(value);
        if (performance.now() - lastTrustedClick > 1500) return;
        try {
          const url = new URL(src);
          if (url.protocol !== 'https:' || !tradeHosts.has(url.hostname) ||
              url.username || url.password || url.port ||
              !(url.pathname.startsWith('/trade/') || url.pathname === '/api/leagues')) return;
          lastTrustedClick = -Infinity;
          notify('open-trade:' + url.href);
        } catch { /* malformed URL */ }
      }
    });
    return element;
  };
  const NativeWebSocket = window.WebSocket;
  class ObservedSocket extends NativeWebSocket {
    constructor(...args) {
      super(...args);
      if (this.url !== 'ws://127.0.0.1:8585/events') return;
      // The upstream browser fallback marks the single surviving client as
      // an Electron overlay when its auto-opened browser tab closes. Claim
      // the native WebKit client using the normal browser-mode IPC message
      // to avoid the backend attempting to focus a non-existent X11 overlay.
      let claimTimer;
      const claim = () => {
        if (this.readyState === NativeWebSocket.OPEN) {
          this.send(JSON.stringify({name:'CLIENT->MAIN::used-recently',payload:{isOverlay:false}}));
        }
      };
      this.addEventListener('open', () => {
        notify('connected');
        claim();
        claimTimer = setInterval(claim, 2000);
      });
      this.addEventListener('close', () => clearInterval(claimTimer));
      this.addEventListener('message', (ev) => {
        if (typeof ev.data !== 'string') return;
        let msg;
        try { msg = JSON.parse(ev.data); } catch { return; }
        if (msg?.name === 'MAIN->CLIENT::item-text' &&
            ['price-check', 'item-check'].includes(msg?.payload?.target)) {
          claim();
          notify('show');
        }
      });
    }
  }
  window.WebSocket = ObservedSocket;
  window.__agirBridge = true;
  notify('booted');
  let pending = false, previous = '', previousMode = '';
  const reportRegions = () => {
    pending = false;
    const root = document.getElementById('overlay-window');
    const rects = [];
    const settings = document.getElementById('widget-2');
    // A wide settings pane prevents clipping the APT settings sidebar.
    // The usual menu/price-check pane remains exactly 480px wide.
    const mode = settings && getComputedStyle(settings).display !== 'none' && settings.getClientRects().length > 0
      ? 'settings' : 'compact';
    if (mode !== previousMode) {
      previousMode = mode;
      notify('mode:' + mode);
    }
    if (root) {
      // Many APT widget roots contain absolutely positioned children and
      // have zero geometry themselves. Use the actual interactive boxes.
      const candidates = new Set([...root.children].slice(1));
      for (const el of root.querySelectorAll('#price-window, .widget-default-style, [class*="_widget_"], .pointer-events-auto, [role="dialog"], iframe')) candidates.add(el);
      for (const element of candidates) {
        const style = getComputedStyle(element), r = element.getBoundingClientRect();
        if (style.display === 'none' || style.visibility === 'hidden' || style.pointerEvents === 'none' || Number(style.opacity) === 0 || !r.width || !r.height) continue;
        const l=Math.max(0,r.left), t=Math.max(0,r.top), rr=Math.min(innerWidth,r.right), bb=Math.min(innerHeight,r.bottom);
        if (rr<=l || bb<=t) continue;
        if (rects.some(([x,y,w,h])=>x<=l&&y<=t&&x+w>=rr&&y+h>=bb)) continue;
        rects.push([Math.floor(l),Math.floor(t),Math.ceil(rr-l)+1,Math.ceil(bb-t)+1]);
        if (rects.length >= 128) break;
      }
    }
    window.__agirRegionCount=rects.length;
    const data=JSON.stringify({viewport:[innerWidth,innerHeight],rects});
    if(data!==previous) { previous=data; notify('regions:'+data); }
  };
  const schedule = () => {
    if (!pending) { pending=true; requestAnimationFrame(reportRegions); }
  };
  const setupRegions=()=>{
    new MutationObserver(schedule).observe(document.documentElement,{subtree:true,childList:true,attributes:true,characterData:true});
    new ResizeObserver(schedule).observe(document.documentElement);
    window.addEventListener('resize',schedule); window.addEventListener('focus',schedule); document.addEventListener('visibilitychange',schedule);
    document.addEventListener('transitionend',schedule,true); document.addEventListener('animationend',schedule,true);
    schedule();
  };
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',setupRegions,{once:true}); else setupRegions();
  window.addEventListener('click', (ev) => {
    if(window.__agirDragging) {ev.preventDefault(); ev.stopImmediatePropagation();return;}
    if(ev.button!==0) return;
    if(ev.isTrusted) lastTrustedClick = performance.now();
    const root=document.getElementById('overlay-window'), t=ev.target;
    // Avoid classifying a settings panel, radio option, or popover as outside.
    if(root && (t===root || t===root.firstElementChild || t===document.body || t===document.documentElement || t.id==='app')) {
      ev.preventDefault();ev.stopImmediatePropagation();notify('hide');
    }
  }, true);
  window.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') { ev.preventDefault(); notify('hide'); }
  }, true);
})();
