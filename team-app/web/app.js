// TLG Team: the bot's hand-overs, notifications by category, Facebook sign-in,
// and posts to the Facebook page (posts.js).
// Plain JS, hash routes, no build step. The API is on the same site under
// /api, so the session cookie is first-party and HttpOnly; this script never
// sees it. Everything from the API that a client typed is escaped before it
// is shown.
(function () {
  "use strict";

  const view = document.getElementById("view");
  const tabs = document.getElementById("tabs");
  const who = document.getElementById("who");
  const teamTab = document.getElementById("tab-team");
  const approvalsTab = document.getElementById("tab-approvals");
  const approvalsCount = document.getElementById("approvals-count");
  let me = null;
  let postsUI = null; // posts.js, made once we know who is signed in
  let listMode = localStorage.getItem("tlg.listMode") || "mine";

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const CHANNEL = { messenger: "Facebook", instagram: "Instagram" };

  async function api(path, opts = {}) {
    const init = { method: opts.method || "GET", credentials: "same-origin", headers: { accept: "application/json" } };
    if (init.method !== "GET") {
      init.headers["x-tlg-team"] = "1";
      init.headers["content-type"] = "application/json";
      init.body = JSON.stringify(opts.body || {});
    }
    const res = await fetch("/api" + path, init);
    let data = {};
    try { data = await res.json(); } catch (e) { /* empty */ }
    if (!res.ok) { const err = new Error(data.error || "HTTP " + res.status); err.status = res.status; err.data = data; throw err; }
    return data;
  }

  function when(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return "";
    const mins = Math.round((Date.now() - d) / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return mins + " min ago";
    if (mins < 24 * 60) return Math.round(mins / 60) + " h ago";
    return d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) + " " + d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  }

  function label(key) {
    if (!me) return key;
    const all = me.catalogue.areas.concat(me.catalogue.kinds);
    const hit = all.find((c) => c.key === key);
    return hit ? hit.label : key.split(":")[1];
  }

  function tags(e) {
    const out = [`<span class="tag">${esc(label("area:" + e.area))}</span>`];
    if (e.kind) out.push(`<span class="tag kind-${esc(e.kind.replace(/\W+/g, "-"))}">${esc(label("kind:" + e.kind))}</span>`);
    if (e.channel) out.push(`<span class="tag channel">${esc(CHANNEL[e.channel] || e.channel)}</span>`);
    return `<div class="tags">${out.join("")}</div>`;
  }

  function setTab(name) {
    tabs.querySelectorAll("a").forEach((a) => a.classList.toggle("on", a.dataset.tab === name));
  }

  // -- views -------------------------------------------------------------

  function loginView(params) {
    tabs.hidden = true; who.textContent = "";
    const error = params.get("error");
    view.innerHTML = `
      <div class="center">
        <h1>The Looking Glass</h1>
        <p class="muted">Hand-overs from the bot, on your phone.</p>
        ${error ? `<p class="notice error">${esc(error)}</p>` : ""}
        <p><a class="btn fb" href="/api/auth/login">Log in with Facebook</a></p>
        <p class="small">Only the TLG team can get in.</p>
        ${standalone() ? "" : `<p><a href="/install">Install the app on your phone</a></p>`}
      </div>`;
  }

  function pendingView() {
    tabs.hidden = true;
    view.innerHTML = `
      <div class="center">
        <h1>Nearly there${me ? ", " + esc(me.name.split(" ")[0]) : ""}</h1>
        <p class="muted">Jess, Carmen or Danny needs to let you in. Ask them to open the Team page.</p>
        <p><button class="btn secondary" id="again">Check again</button></p>
        <p><button class="btn danger" id="out">Log out</button></p>
      </div>`;
    document.getElementById("again").onclick = () => start();
    document.getElementById("out").onclick = logout;
  }

  async function listView() {
    setTab("list");
    view.innerHTML = `
      <h1>Hand-overs</h1>
      <div class="chips">
        <button class="chip ${listMode === "mine" ? "on" : ""}" data-mode="mine">My categories</button>
        <button class="chip ${listMode === "all" ? "on" : ""}" data-mode="all">Everything</button>
      </div>
      ${standalone() ? "" : `<p class="notice install-nudge" id="nudge"><span>Get notifications by installing the app.</span> <a class="btn secondary" href="/install">Install</a></p>`}
      <div id="items"><p class="muted">Loading…</p></div>
      <div id="more"></div>`;
    view.querySelectorAll(".chip").forEach((b) => b.onclick = () => { listMode = b.dataset.mode; localStorage.setItem("tlg.listMode", listMode); listView(); });
    const box = document.getElementById("items");
    const moreBox = document.getElementById("more");
    let first = true;
    async function load(before) {
      const q = new URLSearchParams();
      if (listMode === "mine") q.set("mine", "1");
      if (before) q.set("before", before);
      const data = await api("/escalations?" + q);
      if (first) box.innerHTML = "";
      first = false;
      if (!data.escalations.length && !box.children.length) {
        box.innerHTML = `<p class="muted">Nothing here yet.${listMode === "mine" ? " Hand-overs in your ticked categories show up here." : ""}</p>`;
      }
      box.insertAdjacentHTML("beforeend", data.escalations.map((e) => `
        <a class="card" href="#/e/${encodeURIComponent(e.id)}">
          <div class="row"><span class="client">${esc(e.client || "A client")}</span><span class="when">${esc(when(e.received_at))}</span></div>
          ${tags(e)}
          <p class="snippet">${esc(e.reason || e.latest)}</p>
        </a>`).join(""));
      moreBox.innerHTML = data.next ? `<button class="btn secondary block">Show older</button>` : "";
      if (data.next) moreBox.firstElementChild.onclick = () => load(data.next);
    }
    try { await load(""); } catch (e) { box.innerHTML = `<p class="notice error">Could not load: ${esc(e.message)}</p>`; }
  }

  async function detailView(id) {
    setTab("list");
    view.innerHTML = `<p class="muted">Loading…</p>`;
    let e;
    try { e = await api("/escalations/" + encodeURIComponent(id)); }
    catch (err) { view.innerHTML = `<p class="notice error">${esc(err.message)}</p><p><a href="#/">Back</a></p>`; return; }
    const thread = (e.thread || []).map((m) => `<div class="msg ${esc(m.from)}"><span class="from">${esc(m.from)}</span>${esc(m.text)}</div>`).join("");
    view.innerHTML = `
      <div class="detail">
        <p><a href="#/">‹ Hand-overs</a></p>
        <h1>${esc(e.client || "A client")}</h1>
        ${tags(e)}
        <dl class="facts">
          <dt>Why</dt><dd>${esc(e.reason)}</dd>
          <dt>For</dt><dd>${esc(e["for"])}</dd>
          <dt>When</dt><dd>${esc(new Date(e.received_at).toLocaleString("en-GB"))}</dd>
        </dl>
        <h2>Latest message</h2>
        <div class="quote">${esc(e.latest)}</div>
        ${thread ? `<h2>Conversation</h2><div class="thread">${thread}</div>` : ""}
        ${e.note ? `<p class="small">${esc(e.note)}</p>` : ""}
        ${/^https:\/\/business\.facebook\.com\//.test(e.inbox_url || "") ? `<p class="actions"><a class="btn block" href="${esc(e.inbox_url)}" target="_blank" rel="noopener">Reply in Business Suite</a></p>` : ""}
      </div>`;
  }

  function isIOS() { return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1); }
  function standalone() { return window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true; }
  function pushSupported() { return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window; }

  function b64ToBytes(b64) {
    const pad = "=".repeat((4 - (b64.length % 4)) % 4);
    const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  }

  async function currentSubscription() {
    if (!pushSupported()) return null;
    const reg = await navigator.serviceWorker.getRegistration();
    return reg ? reg.pushManager.getSubscription() : null;
  }

  async function enablePush() {
    // Ask first, straight from the tap: iPhone only shows the prompt when it
    // comes directly from the user's gesture, not after a network call.
    const permission = await Notification.requestPermission();
    if (permission !== "granted") throw new Error("Notifications were not allowed. Turn them on for TLG in your phone's settings.");
    const { key } = await api("/push/key");
    if (!key) throw new Error("Notifications are not set up on the server yet");
    const reg = await navigator.serviceWorker.register("/sw.js");
    await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(key) });
    await api("/push/subscribe", { method: "POST", body: { subscription: sub.toJSON(), device: navigator.userAgent } });
  }

  async function disablePush() {
    const sub = await currentSubscription();
    if (!sub) return;
    await api("/push/unsubscribe", { method: "POST", body: { endpoint: sub.endpoint } });
    await sub.unsubscribe();
  }

  async function settingsView() {
    setTab("settings");
    const chosen = new Set(me.categories);
    const box = (items, title) => `
      <fieldset><legend>${title}</legend>
        ${items.map((c) => `<label class="tick"><input type="checkbox" value="${esc(c.key)}" ${chosen.has(c.key) ? "checked" : ""}> ${esc(c.label)}</label>`).join("")}
      </fieldset>`;
    let pushBlock;
    if (isIOS() && !standalone()) {
      pushBlock = `<p class="notice">On iPhone, notifications only work from the home screen: tap <b>Share</b>, then <b>Add to Home Screen</b>, open TLG from there and come back to this page.</p>`;
    } else if (!pushSupported()) {
      pushBlock = `<p class="notice">This browser cannot show notifications. Try Chrome on Android, or Safari on iPhone from the home screen.</p>`;
    } else {
      const sub = await currentSubscription().catch(() => null);
      pushBlock = sub
        ? `<p class="notice ok">Notifications are on for this phone.</p>
           <div class="actions"><button class="btn secondary" id="test">Send a test</button><button class="btn danger" id="pushoff">Turn off</button></div>`
        : `<div class="actions"><button class="btn" id="pushon">Turn on notifications</button></div>`;
    }
    view.innerHTML = `
      <h1>Settings</h1>
      <h2>Notifications on this phone</h2>
      <div id="pushmsg"></div>
      ${pushBlock}
      <h2>What I want to hear about</h2>
      <p class="small">You get a notification when a hand-over is in any category you tick: tick Hair and you get every hair hand-over; tick Complaints and you get every complaint.</p>
      <form id="prefs">
        ${box(me.catalogue.areas, "Treatments")}
        ${box(me.catalogue.kinds, "Type of hand-over")}
        <button class="btn block" type="submit">Save</button>
        <p id="saved" class="small" aria-live="polite"></p>
      </form>
      <h2>Account</h2>
      <p class="small">Logged in as ${esc(me.name)} (${esc(me.role)}).</p>
      <button class="btn danger" id="out">Log out</button>`;
    const msg = document.getElementById("pushmsg");
    const run = async (fn, ok) => {
      try { await fn(); if (ok) msg.innerHTML = `<p class="notice ok">${ok}</p>`; else settingsView(); }
      catch (e) { msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
    };
    const on = document.getElementById("pushon"); if (on) on.onclick = () => run(enablePush);
    const off = document.getElementById("pushoff"); if (off) off.onclick = () => run(disablePush);
    const test = document.getElementById("test"); if (test) test.onclick = () => run(() => api("/push/test", { method: "POST" }), "Test sent. It should arrive in a few seconds.");
    document.getElementById("out").onclick = logout;
    document.getElementById("prefs").onsubmit = async (ev) => {
      ev.preventDefault();
      const picked = [...view.querySelectorAll("#prefs input:checked")].map((i) => i.value);
      const saved = document.getElementById("saved");
      try { me = await api("/me/preferences", { method: "PUT", body: { categories: picked } }); saved.textContent = "Saved."; }
      catch (e) { saved.textContent = "Could not save: " + e.message; }
    };
  }

  async function teamView() {
    setTab("team");
    if (me.role !== "admin") { location.hash = "#/"; return; }
    view.innerHTML = `<h1>Team</h1><p class="muted">Loading…</p>`;
    let data;
    try { data = await api("/team"); } catch (e) { view.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; return; }
    const rows = data.members.map((m) => `
      <div class="card member" data-id="${esc(m.fb_id)}">
        <div>
          <div class="client">${esc(m.name)}${m.fb_id === me.fb_id ? " (you)" : ""}</div>
          <div class="small status-${esc(m.status)}">${m.status === "pending" ? "Waiting to be let in" : m.status === "removed" ? "Removed" : esc(m.role === "admin" ? "Admin" : "User")}</div>
          ${m.ad && m.status === "active" ? `<div class="small ${m.ad.left < 100 ? "error" : ""}">Adverts: £${(m.ad.used / 100).toFixed(2)} of £${(m.ad.limit / 100).toFixed(0)} used${m.ad_last_reset ? `; last reset ${esc(new Date(m.ad_last_reset.at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }))} by ${esc(m.ad_last_reset.by)} (£${(m.ad_last_reset.paid_pence / 100).toFixed(2)} paid)` : ""}</div>
            ${m.ad.used ? `<button class="btn secondary" data-reset="${esc(m.fb_id)}" data-used="${m.ad.used}">Paid: reset to £0</button>` : ""}` : ""}
        </div>
        ${m.fb_id === me.fb_id ? "" : `
        <div class="actions">
          <select aria-label="Role"><option value="user" ${m.role === "user" ? "selected" : ""}>User</option><option value="admin" ${m.role === "admin" ? "selected" : ""}>Admin</option></select>
          ${m.status === "active" ? `<button class="btn danger" data-status="removed">Remove</button>` : `<button class="btn" data-status="active">Let in</button>`}
        </div>`}
      </div>`).join("");
    view.innerHTML = `<h1>Team</h1>
      <p class="small">Everyone who has logged in. New people wait here until an admin lets them in. Users have a £60 advert limit; once they have paid what they used, reset it here.</p>
      <div id="teammsg"></div>${rows}`;
    view.querySelectorAll(".member[data-id]").forEach((row) => {
      const id = row.dataset.id;
      const select = row.querySelector("select");
      const msg = document.getElementById("teammsg");
      const save = async (body) => {
        try { await api("/team/" + encodeURIComponent(id), { method: "POST", body }); teamView(); }
        catch (e) { msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
      };
      if (select) select.onchange = () => save({ role: select.value });
      row.querySelectorAll("button[data-status]").forEach((b) => b.onclick = () => save({ status: b.dataset.status, role: select ? select.value : undefined }));
      const reset = row.querySelector("button[data-reset]");
      if (reset) reset.onclick = async () => {
        if (!confirm(`Has ${row.querySelector(".client").textContent} paid £${(Number(reset.dataset.used) / 100).toFixed(2)}? This sets her advert spend back to £0.`)) return;
        try { await api("/team/" + encodeURIComponent(id) + "/ad-reset", { method: "POST" }); teamView(); }
        catch (e) { msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
      };
    });
  }

  async function logout() {
    try { await api("/auth/logout", { method: "POST" }); } catch (e) { /* signed out anyway */ }
    me = null;
    location.hash = "#/login";
  }

  // -- routing -----------------------------------------------------------

  async function render() {
    const [path, query] = (location.hash.slice(1) || "/").split("?");
    const params = new URLSearchParams(query || "");
    if (path === "/login") return loginView(params);
    if (!me) return start();
    if (me.status !== "active") return pendingView();
    tabs.hidden = false;
    teamTab.hidden = me.role !== "admin";
    approvalsTab.hidden = me.role !== "admin";
    showApprovals(me.approvals);
    refreshApprovals();
    who.textContent = me.name.split(" ")[0];
    if (path.startsWith("/e/")) return detailView(decodeURIComponent(path.slice(3)));
    if (path === "/posts" || path.startsWith("/posts/")) {
      postsUI = postsUI || window.TLGPosts({ api, esc, when, setTab, view, me: () => me, refreshApprovals });
      if (path === "/posts") return postsUI.list();
      if (path === "/posts/new") return postsUI.compose();
      return postsUI.detail(decodeURIComponent(path.slice(7)));
    }
    if (path === "/approvals") {
      postsUI = postsUI || window.TLGPosts({ api, esc, when, setTab, view, me: () => me, refreshApprovals });
      return postsUI.approvals();
    }
    if (path === "/settings") return settingsView();
    if (path === "/team") return teamView();
    return listView();
  }

  // Admins: the number of posts waiting for them, on the tab and the app icon.
  function showApprovals(n) {
    n = me && me.role === "admin" ? Number(n) || 0 : 0;
    approvalsCount.hidden = !n;
    approvalsCount.textContent = n > 99 ? "99+" : String(n);
    if ("setAppBadge" in navigator) { (n ? navigator.setAppBadge(n) : navigator.clearAppBadge()).catch(() => {}); }
  }
  let lastCount = 0;
  async function refreshApprovals(force) {
    if (!me || me.role !== "admin" || (!force && Date.now() - lastCount < 20000)) return;
    lastCount = Date.now();
    try { const fresh = await api("/me"); me.approvals = fresh.approvals; showApprovals(fresh.approvals); } catch (e) { /* next time */ }
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshApprovals(true); });

  async function start() {
    try { me = await api("/me"); }
    catch (e) {
      if (e.status === 401) { location.hash = "#/login"; return loginView(new URLSearchParams()); }
      view.innerHTML = `<p class="notice error">Could not reach the TLG app: ${esc(e.message)}</p>`;
      return;
    }
    render();
  }

  window.addEventListener("hashchange", render);
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
    navigator.serviceWorker.addEventListener("message", (ev) => { if (ev.data && ev.data.open) location.hash = ev.data.open.replace(/^\/?/, ""); });
  }
  const [path] = (location.hash.slice(1) || "/").split("?");
  if (path === "/login") render(); else start();
})();
