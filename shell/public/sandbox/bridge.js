// SPDX-License-Identifier: Apache-2.0
// Pont de la sandbox des extensions (D6, GEO-20, ADR 0031) : sert le contrat DOM v1 à l'élément de
// l'extension au-dessus de postMessage. Tourne dans une iframe d'origine opaque ; ne parle qu'au
// parent. Protocole : shell/src/builder/sandbox/protocol.ts (SANDBOX_PROTOCOL = 1).
(function () {
  "use strict";
  var PROTOCOL = 1;
  var parentWin = window.parent;
  var manifest = null;
  var el = null;
  var pending = null;
  var readySent = false;

  function send(msg) {
    msg.gs = PROTOCOL;
    // Origine du parent inconnue d'une origine opaque : "*" ; rien de secret ne sort d'ici.
    parentWin.postMessage(msg, "*");
  }

  function plain(value) {
    try {
      return JSON.parse(JSON.stringify(value === undefined ? null : value));
    } catch {
      return null;
    }
  }

  // Doit rester identique à sandboxCsp() de protocol.ts (bridge.test.ts le vérifie).
  function csp(m) {
    var list = function (hosts, fallback) {
      return hosts && hosts.length ? hosts.join(" ") : fallback;
    };
    return (
      "default-src 'none'; script-src " +
      new URL(m.moduleUrl).origin +
      "; connect-src " +
      list(m.connectHosts, "'none'") +
      "; img-src data: blob:" +
      (m.imgHosts && m.imgHosts.length ? " " + m.imgHosts.join(" ") : "") +
      "; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; form-action 'none'"
    );
  }

  function applyState(state) {
    el.props = state.props || {};
    el.data = state.data;
    el.user = state.user;
    el.variables = state.variables || {};
    el.theme = state.theme;
    el.mode = state.mode;
    el.breakpoint = state.breakpoint;
    el.sdkVersion = 1;
    el.navigate = function (pageId) {
      send({ type: "navigate", pageId: String(pageId) });
    };
    // Le parent applique les règles (inerte en édition, variable inconnue ignorée).
    el.setVariable = function (name, value) {
      send({ type: "setVariable", name: String(name), value: plain(value) });
    };
    el.setFilter = function (sourceId, query) {
      send({ type: "setFilter", sourceId: String(sourceId), query: plain(query) || {} });
    };
    if (!readySent) {
      readySent = true;
      el.dispatchEvent(new CustomEvent("gs:ready", { detail: { sdkVersion: 1 } }));
    }
  }

  function mount() {
    el = document.createElement(manifest.tag);
    (manifest.events || []).forEach(function (name) {
      el.addEventListener(name, function (e) {
        send({ type: "event", name: name, detail: plain(e.detail) });
      });
    });
    document.body.appendChild(el);
    applyState(pending);
    send({ type: "mounted" });
  }

  function init(m, state) {
    manifest = m;
    pending = state;
    var meta = document.createElement("meta");
    meta.httpEquiv = "Content-Security-Policy";
    meta.content = csp(m);
    document.head.insertBefore(meta, document.head.firstChild);
    var script = document.createElement("script");
    script.type = "module";
    script.src = m.moduleUrl;
    if (m.integrity) script.integrity = m.integrity;
    script.crossOrigin = "anonymous";
    script.onerror = function () {
      send({ type: "error", message: "module failed to load or failed its integrity check" });
    };
    document.head.appendChild(script);
    customElements.whenDefined(m.tag).then(mount);
  }

  window.addEventListener("message", function (e) {
    if (e.source !== parentWin) return;
    var d = e.data;
    if (!d || d.gs !== PROTOCOL) return;
    if (d.type === "init" && !manifest) init(d.manifest, d.state);
    else if (d.type === "state") {
      if (el) applyState(d.state);
      else pending = d.state;
    } else if (d.type === "action" && el && (manifest.actions || []).indexOf(d.name) >= 0) {
      if (typeof el[d.name] === "function") el[d.name](d.payload);
    }
  });

  send({ type: "hello" });
})();
