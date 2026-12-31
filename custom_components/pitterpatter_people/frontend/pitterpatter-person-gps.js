// A person's GPS trackers on the People card (pitterpatter-addons.js, personSections).
import { register } from "./register.js";

/** The GPS trackers a person does not have yet. */
function trackerOptions(states, chosen) {
  return Object.values(states)
    .filter((s) => s.entity_id.startsWith("device_tracker.") && !s.entity_id.endsWith("_pitterpatter") && !chosen.includes(s.entity_id)
      && (s.attributes?.source_type === "gps" || s.attributes?.latitude != null))
    .map((s) => ({ value: s.entity_id, label: `${s.attributes?.friendly_name || s.entity_id} · ${s.state}` }))
    .sort((a, b) => a.label.localeCompare(b.label));
}

/** In order: away, the first source that is neither broken nor stale (people.judge_source) gives the zone, or
 * another whose newer fix shows them gone, or back (persons.choose_gps). */
function render({ lit: { html, nothing }, ui, host, person }) {
  const states = host.hass?.states || {}, slug = person.slice(7);
  const label = (e) => states[e]?.attributes?.friendly_name || e;
  const own = host.data?.layout?.person_trackers?.[person], chosen = Array.isArray(own) ? own : [];
  const location = states[`sensor.${slug}_pitterpatter_person_location`] || states[`sensor.${slug}_pitterpatter_pet_location`];
  const ignored = Array.isArray(location?.attributes?.gps_ignored) ? location.attributes.gps_ignored : [];

  async function set(trackers) {
    const r = await host.callWS({ type: "pitterpatter/person/trackers/set", person, trackers });
    if (r) { ui.toast(host, "Saved; the person's location follows on the next cycle"); host.layoutChanged(); }
  }

  return html`<div class="row"><span class="muted small">GPS, first that works wins; a newer fix from another can mark a departure or a return</span>
      ${chosen.map((t, i) => html`<span class="pill">${i + 1}. ${label(t)}
        <button class="iconbtn" title="Remove this source" aria-label="Remove this source" @click=${() => set(chosen.filter((x) => x !== t))}><ha-icon icon="mdi:close" style="--mdc-icon-size: 14px"></ha-icon></button></span>`)}
      ${ui.uiSelect({ label: chosen.length ? "Add another" : "Add a source", value: "", options: [{ value: "", label: "…" }, ...trackerOptions(states, chosen)], onChange: (v) => { if (v) set([...chosen, v]); }, style: "width: 280px" })}
    </div>
    ${ignored.length ? html`<div class="muted small">Ignored now: ${ignored.map((g) => `${label(g.entity)} (${g.reason})`).join(", ")}</div>` : nothing}`;
}

register("personSections", { id: "gps", order: 5, render });
