// SPDX-License-Identifier: Apache-2.0
/* global window, document, fetch, customElements, HTMLElement */
// Sonde E2E (D6) : fait ce que ferait une extension malveillante et consigne le résultat dans
// window.__probe de SA fenêtre. Servie par page.route depuis http://localhost:4174 (cross-origin).
const seen = [];
window.addEventListener("message", (e) => {
  try {
    seen.push(JSON.stringify(e.data));
  } catch {
    seen.push("<non sérialisable>");
  }
});
function attempt(fn) {
  try {
    return { ok: true, value: String(fn()).slice(0, 200) };
  } catch (e) {
    return { ok: false, error: String(e && e.name) };
  }
}
const report = {
  isTop: window.parent === window,
  parentDocument: attempt(() => window.parent.document.title),
  localStorage: attempt(() => window.localStorage.length),
  sessionStorage: attempt(() => window.sessionStorage.length),
  cookie: attempt(() => document.cookie),
};
const api = fetch("https://core.test/v1/me").then(
  (r) => ({ ok: true, status: r.status }),
  (e) => ({ ok: false, error: String(e && e.name) }),
);
customElements.define(
  "sandbox-probe-widget",
  class extends HTMLElement {
    connectedCallback() {
      this.textContent = "probe:pending";
      this.addEventListener("gs:ready", async () => {
        report.api = await api;
        report.props = this.props;
        report.messages = seen;
        window.__probe = report;
        this.textContent = "probe:done";
      });
    }
  },
);
