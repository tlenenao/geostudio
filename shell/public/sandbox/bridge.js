// SPDX-License-Identifier: Apache-2.0
// Pont de la sandbox des extensions (D6, GEO-20, ADR 0031) : sert le contrat DOM v1 à l'élément de
// l'extension au-dessus de postMessage. Tourne dans une iframe d'origine opaque ; ne parle qu'au
// parent. Protocole : shell/src/builder/sandbox/protocol.ts (SANDBOX_PROTOCOL = 1). P08 : un init
// en enveloppe 2 négocie le protocole v2 et sert le contrat DOM v2 (sélection) ; le salut reste en 1.
(function () {
  "use strict";
  // Refus d'exécution hors origine opaque : frame.html encadré sans attribut `sandbox` (ou ouvert
  // directement) ferait tourner le module d'extension sur l'origine du shell.
  if (window.origin !== "null") return;
  var protocol = 1; // fixé par l'enveloppe de l'init (1 ou 2), puis exigé de tout message
  var parentWin = window.parent;
  var manifest = null;
  var el = null;
  var pending = null;
  var readySent = false;

  function send(msg) {
    msg.gs = protocol;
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

  // Liste blanche des variables CSS relayées ; identique à SANDBOX_CSS_VARS de protocol.ts.
  var CSS_VARS = [
    // Thème d'app de l'auteur (historique) ; --gs-color-* = alias dépréciés.
    "--gs-color-primary",
    "--gs-color-background",
    "--gs-color-surface",
    "--gs-color-text",
    "--gs-color-muted",
    "--gs-color-border",
    "--gs-font",
    "--gs-radius",
    "--gs-space",
    // Couleurs sémantiques (look, ambiance, marque du tenant, thème d'app).
    "--gs-background",
    "--gs-surface",
    "--gs-raised",
    "--gs-sunken",
    "--gs-ink",
    "--gs-ink-2",
    "--gs-ink-3",
    "--gs-rule",
    "--gs-rule-2",
    "--gs-control",
    "--gs-accent",
    "--gs-accent-soft",
    "--gs-accent-ink",
    "--gs-on-accent",
    "--gs-focus",
    "--gs-ai",
    "--gs-ai-soft",
    "--gs-ok",
    "--gs-ok-soft",
    "--gs-warn",
    "--gs-warn-soft",
    "--gs-danger",
    "--gs-danger-soft",
    "--gs-on-danger",
    "--gs-primary",
    "--gs-text",
    "--gs-muted",
    "--gs-border",
    // Forme : rayons, ombres, polices.
    "--gs-radius-sm",
    "--gs-radius-md",
    "--gs-radius-lg",
    "--gs-radius-pill",
    "--gs-shadow-sm",
    "--gs-shadow-md",
    "--gs-shadow-lg",
    "--gs-font-ui",
    "--gs-font-display",
    "--gs-font-mono",
  ];
  // Valeur sûre : courte, sans séparateur de déclaration, bloc, commentaire, url() ni @.
  var SAFE_VALUE = /^[^;{}<>\\@]{0,200}$/;
  function applyCssVars(vars) {
    if (!isObject(vars)) return;
    CSS_VARS.forEach(function (name) {
      var v = vars[name];
      if (typeof v !== "string" || !SAFE_VALUE.test(v) || /url\(|\/\*|expression/i.test(v)) return;
      // CSSOM : autorisé par la CSP (seuls les attributs style="" sont filtrés).
      document.documentElement.style.setProperty(name, v);
    });
  }

  function applyState(state) {
    applyCssVars(state.cssVars);
    el.props = state.props || {};
    el.data = state.data;
    el.user = state.user;
    el.variables = state.variables || {};
    el.theme = state.theme;
    el.mode = state.mode;
    el.breakpoint = state.breakpoint;
    el.sdkVersion = protocol;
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
    if (protocol === 2) {
      // Contrat DOM v2 : le parent applique la portée de sélection et les règles (édition inerte).
      el.crossFilter = state.crossFilter || {};
      el.setSelection = function (datasetId, field, value) {
        send({
          type: "setSelection",
          datasetId: String(datasetId),
          field: String(field),
          value: plain(value),
        });
      };
      el.clearSelection = function (datasetId) {
        send({ type: "clearSelection", datasetId: String(datasetId) });
      };
    }
    if (!readySent) {
      readySent = true;
      el.dispatchEvent(new CustomEvent("gs:ready", { detail: { sdkVersion: protocol } }));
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
    applyCssVars(state.cssVars);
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
    customElements
      .whenDefined(m.tag)
      .then(mount)
      .catch(function () {
        send({ type: "error", message: "extension element failed to mount" });
      });
  }

  var isObject = function (v) {
    return typeof v === "object" && v !== null && !Array.isArray(v);
  };
  var isStringList = function (v) {
    return (
      Array.isArray(v) &&
      v.every(function (s) {
        return typeof s === "string";
      })
    );
  };
  function validManifest(m) {
    if (!isObject(m) || typeof m.moduleUrl !== "string" || typeof m.tag !== "string") return false;
    if (m.integrity !== null && typeof m.integrity !== "string") return false;
    var lists = ["events", "actions", "connectHosts", "imgHosts"].every(function (k) {
      return isStringList(m[k]);
    });
    if (!lists) return false;
    try {
      new URL(m.moduleUrl);
    } catch {
      return false;
    }
    return true;
  }

  window.addEventListener("message", function (e) {
    if (e.source !== parentWin) return;
    var d = e.data;
    if (!d) return;
    if (d.type === "init" && !manifest && (d.gs === 1 || d.gs === 2)) protocol = d.gs;
    if (d.gs !== protocol) return;
    if (d.type === "init" && !manifest) {
      if (!validManifest(d.manifest) || !isObject(d.state)) {
        send({ type: "error", message: "malformed init message" });
        return;
      }
      init(d.manifest, d.state);
    } else if (d.type === "state") {
      if (!isObject(d.state)) {
        send({ type: "error", message: "malformed state message" });
        return;
      }
      if (el) applyState(d.state);
      else {
        pending = d.state;
        applyCssVars(d.state.cssVars);
      }
    } else if (d.type === "action" && el && (manifest.actions || []).indexOf(d.name) >= 0) {
      if (typeof el[d.name] === "function") el[d.name](d.payload);
    }
  });

  send({ type: "hello" });
})();
