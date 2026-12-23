// widget.js — gabarit d'extension GeoStudio (contrat DOM v1, adapté en manifeste v2 par le cœur).
//
// Copiez ce dossier, renommez le tag ici ET dans manifest.json, puis recalculez `integrity`
// (voir README.md). Aucune étape de build, aucune dépendance : APIs natives du navigateur.
// Guide : docs/guides/2026-07-13-ecrire-un-widget-web-component.md.
const TAG = "editeur-mon-widget";

class MonWidget extends HTMLElement {
  // GeoStudio pose props, data, user, navigate… comme PROPRIÉTÉS DOM, puis émet `gs:ready`.
  set props(value) {
    this._props = value || {};
    this._render();
  }

  set data(value) {
    this._data = value;
    this._render();
  }

  connectedCallback() {
    this._render();
  }

  // Action déclarée dans manifest.json (`actions`) : GeoStudio appelle la méthode de même nom.
  refresh() {
    this._render();
  }

  _render() {
    const records = this._data?.records ?? [];
    const title = document.createElement("strong");
    // Toujours textContent, jamais innerHTML : props et données viennent de l'utilisateur.
    title.textContent = this._props?.title || "Mon widget";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${records.length} enregistrement(s)`;
    // Événement déclaré dans manifest.json (`events`) ; detail sérialisable en JSON (sandbox).
    button.addEventListener("click", () =>
      this.dispatchEvent(new CustomEvent("selected", { detail: { count: records.length } })),
    );
    this.replaceChildren(title, button);
  }
}

if (!customElements.get(TAG)) {
  customElements.define(TAG, MonWidget);
}
