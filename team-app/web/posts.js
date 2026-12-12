// TLG Team, posts (plan job 22, stage 2): photos and text, the AI writer,
// approvals, publishing to the Facebook Page, and boosting posts as adverts
// (Facebook and Instagram). app.js calls window.TLGPosts(ctx)
// once and routes #/posts, #/posts/new and #/posts/<id> here.
(function () {
  "use strict";

  const ARTISTS = ["Jess", "Carmen", "Sav", "Amber", "Lori-Dee", "Sophie", "Bernadette", "Elissa", "Drew"];
  const STATUS = {
    pending: "Waiting for approval",
    published: "On Facebook",
    hidden: "Hidden test post",
    rejected: "Not approved",
    failed: "Facebook refused it",
  };
  const MAX_PHOTOS = 10;
  const BOOST_STATUS = {
    pending: "Boost waits for the post",
    rejected: "Boost not approved",
    failed: "Boost did not start",
    review: "Advert: Facebook is checking it",
    running: "Advert running",
    problem: "Advert has a problem",
    refused: "Advert turned down by Facebook",
    stopped: "Advert stopped",
    finished: "Advert finished",
  };
  const GOALS = { engagement: "Likes, comments and shares", reach: "Seen by as many people as possible" };
  const MAX_BUDGET = 50;
  const ages = () => Array.from({ length: 48 }, (_, i) => i + 18);
  const money = (pence) => "£" + (pence / 100).toFixed(2);
  const defaultBoost = () => ({ total: 20, days: 5, goal: "engagement", age_min: 18, age_max: 65, gender: "all",
    places: [{ type: "salon", name: "The Looking Glass", radius: 10 }], interests: [], instagram: true });
  const copyBoost = (b) => ({ total: b.total_pence / 100, days: b.days, goal: b.goal, age_min: b.age_min, age_max: b.age_max,
    gender: b.gender, places: JSON.parse(JSON.stringify(b.places || [])), interests: JSON.parse(JSON.stringify(b.interests || [])),
    instagram: b.instagram !== false });

  window.TLGPosts = function (ctx) {
    const { api, esc, when, setTab } = ctx;
    const view = ctx.view;
    // The post being written survives a trip to another tab and back.
    let draft = blank();

    function blank() { return { photos: [], brief: "", artist: "", text: "", visible: false, suggestions: [], boostOn: false, boost: defaultBoost() }; }
    const isAdmin = () => ctx.me().role === "admin";
    const fbLink = (url) => /^https:\/\/(www\.|m\.|business\.)?facebook\.com\//.test(url || "") ? url : "";

    function statusTag(p) { return `<span class="tag post-${esc(p.status)}">${esc(STATUS[p.status] || p.status)}</span>`; }
    function boostTag(p) {
      const b = (p.boosts || [])[p.boosts.length - 1];
      return b ? `<span class="tag boost-${esc(b.status)}">${esc(BOOST_STATUS[b.status] || b.status)} · ${esc(b.summary)}</span>` : "";
    }

    // -- the boost editor: budget, days, places, people -------------------
    // Fills `box`; edits `spec` in place; returns nothing. Meta's own lists
    // back the place and interest search; the reach estimate follows changes.

    function boostEditor(box, spec) {
      const uid = "b" + Math.random().toString(36).slice(2, 7);
      const $ = (id) => box.querySelector("#" + uid + id);
      box.innerHTML = `
        <div class="boost">
          <div class="two">
            <label class="field">Budget (£, ${MAX_BUDGET} at most)<input id="${uid}total" type="number" inputmode="decimal" min="1" max="${MAX_BUDGET}" step="1" value="${esc(spec.total)}"></label>
            <label class="field">Days<input id="${uid}days" type="number" inputmode="numeric" min="1" max="30" step="1" value="${esc(spec.days)}"></label>
          </div>
          <p class="daily" id="${uid}daily"></p>
          <label class="field">What do you want?
            <select id="${uid}goal">${Object.entries(GOALS).map(([k, v]) => `<option value="${k}" ${spec.goal === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
          <h3>Where</h3>
          <div id="${uid}places"></div>
          <label class="field">Add a town, postcode area or county
            <input id="${uid}placeq" type="search" placeholder="Telford, SY3, Shropshire…" autocomplete="off"></label>
          <div class="results" id="${uid}placer"></div>
          <h3>Who</h3>
          <div class="two">
            <label class="field">Age from<select id="${uid}amin">${ages().map((a) => `<option ${a === spec.age_min ? "selected" : ""}>${a}</option>`).join("")}</select></label>
            <label class="field">to<select id="${uid}amax">${ages().map((a) => `<option value="${a}" ${a === spec.age_max ? "selected" : ""}>${a === 65 ? "65+" : a}</option>`).join("")}</select></label>
          </div>
          <label class="field">Gender<select id="${uid}gender">
            <option value="all" ${spec.gender === "all" ? "selected" : ""}>Everyone</option>
            <option value="women" ${spec.gender === "women" ? "selected" : ""}>Women</option>
            <option value="men" ${spec.gender === "men" ? "selected" : ""}>Men</option></select></label>
          <div class="chips" id="${uid}ints"></div>
          <label class="field">Interests (optional): people into…
            <input id="${uid}intq" type="search" placeholder="nails, beauty salons, weddings…" autocomplete="off"></label>
          <div class="results" id="${uid}intr"></div>
          <label class="tick"><input type="checkbox" id="${uid}ig" ${spec.instagram ? "checked" : ""}> Show on Instagram too</label>
          <p class="estimate" id="${uid}est" aria-live="polite"></p>
          <p class="small" id="${uid}limit"></p>
        </div>`;

      const num = (v) => Number(String(v).replace(/[^0-9.]/g, ""));
      // Users have an advert limit (admins none): show what is left, fresh from the server.
      let room = null;
      api("/me").then((m) => { room = m.ad; daily(); }).catch(() => {});
      function daily() {
        const total = num(spec.total), days = Math.round(num(spec.days));
        const out = $("daily");
        if (!total || !days) { out.textContent = "Enter a budget and the number of days."; out.className = "daily"; return; }
        if (total > MAX_BUDGET) { out.textContent = `£${MAX_BUDGET} per boost at most.`; out.className = "daily error"; return; }
        if (days > 30) { out.textContent = "30 days at most."; out.className = "daily error"; return; }
        const per = total / days;
        const ends = new Date(Date.now() + days * 864e5).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
        if (per < 1) { out.textContent = `£${per.toFixed(2)} a day is too little: Facebook needs about £1 a day. £${total} covers ${Math.max(1, Math.floor(total))} days at most.`; out.className = "daily error"; return; }
        out.innerHTML = `<strong>£${per.toFixed(2)} a day</strong> for ${days} day${days === 1 ? "" : "s"}, ends ${esc(ends)}. Never more than £${total.toFixed(2)} in total.`;
        out.className = "daily";
        const lim = $("limit");
        if (room) {
          const left = room.left / 100;
          lim.textContent = total > left
            ? (left < 1 ? `Your £${(room.limit / 100).toFixed(0)} advert limit is used up. Pay Jess, Carmen or Danny and they will reset it.`
              : `Over your limit: £${left.toFixed(2)} left of £${(room.limit / 100).toFixed(0)}.`)
            : `£${left.toFixed(2)} left of your £${(room.limit / 100).toFixed(0)} advert limit; this boost uses £${total.toFixed(2)} of it.`;
          lim.className = total > left ? "small error" : "small";
        }
      }

      function drawPlaces() {
        $("places").innerHTML = spec.places.map((p, i) => {
          let ctl = "";
          if (p.type === "salon") ctl = `<label class="radius">within <output>${p.radius}</output> miles<input type="range" min="1" max="25" value="${p.radius}" data-i="${i}"></label>`;
          else if (p.type === "city") ctl = `<select data-i="${i}">${[[0, "this town only"], [10, "+10 miles around"], [15, "+15 miles"], [25, "+25 miles"], [50, "+50 miles"]].map(([v, t]) => `<option value="${v}" ${Number(p.radius || 0) === v ? "selected" : ""}>${t}</option>`).join("")}</select>`;
          else ctl = `<span class="small">${p.type === "zip" ? "postcode area" : "county / region"}</span>`;
          return `<div class="place"><span class="client">${esc(p.type === "salon" ? "📍 The Looking Glass" : p.name)}</span>${ctl}
            <button class="remove" data-x="${i}" aria-label="Remove ${esc(p.name)}">×</button></div>`;
        }).join("") || `<p class="notice error">Pick at least one place.</p>`;
        $("places").querySelectorAll("input[type=range]").forEach((r) => r.oninput = () => {
          spec.places[Number(r.dataset.i)].radius = Number(r.value); r.previousElementSibling.textContent = r.value; changed(); });
        $("places").querySelectorAll("select").forEach((sel) => sel.onchange = () => { spec.places[Number(sel.dataset.i)].radius = Number(sel.value); changed(); });
        $("places").querySelectorAll("[data-x]").forEach((b) => b.onclick = () => { spec.places.splice(Number(b.dataset.x), 1); drawPlaces(); changed(); });
      }

      function drawInterests() {
        $("ints").innerHTML = spec.interests.map((it, i) => `<button class="chip on" data-i="${i}" aria-label="Remove ${esc(it.name)}">${esc(it.name)} ×</button>`).join("");
        $("ints").querySelectorAll("button").forEach((b) => b.onclick = () => { spec.interests.splice(Number(b.dataset.i), 1); drawInterests(); changed(); });
      }

      function searcher(input, out, kind, pick) {
        let timer = 0, seq = 0;
        input.oninput = () => {
          clearTimeout(timer);
          const q = input.value.trim();
          if (q.length < 2) { out.innerHTML = ""; return; }
          timer = setTimeout(async () => {
            const mine = ++seq;
            try {
              const { results } = await api(`/ads/search?kind=${kind}&q=${encodeURIComponent(q)}`);
              if (mine !== seq) return;
              out.innerHTML = results.length ? results.map((r, i) => `<button class="result" data-i="${i}">${esc(r.name)}${r.where ? ` <span class="small">${esc(r.where)}</span>` : ""}${r.type && r.type !== "city" ? ` <span class="small">(${r.type === "zip" ? "postcode" : "county"})</span>` : ""}</button>`).join("") : `<p class="small">Nothing found.</p>`;
              out.querySelectorAll("button").forEach((b) => b.onclick = () => { pick(results[Number(b.dataset.i)]); input.value = ""; out.innerHTML = ""; });
            } catch (e) { out.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
          }, 400);
        };
      }
      searcher($("placeq"), $("placer"), "place", (r) => {
        if (spec.places.some((p) => p.key === r.key)) return;
        spec.places.push({ type: r.type, key: r.key, name: r.name, radius: r.type === "city" ? 10 : 0 });
        drawPlaces(); changed();
      });
      searcher($("intq"), $("intr"), "interest", (r) => {
        if (spec.interests.some((i) => i.id === r.id) || spec.interests.length >= 10) return;
        spec.interests.push({ id: r.id, name: r.name });
        drawInterests(); changed();
      });

      let estTimer = 0, estSeq = 0;
      function changed() {
        daily();
        clearTimeout(estTimer);
        const est = $("est");
        if (!spec.places.length) { est.textContent = ""; return; }
        est.textContent = "Working out how many people…";
        estTimer = setTimeout(async () => {
          const mine = ++estSeq;
          try {
            const out = await api("/ads/estimate", { method: "POST", body: spec });
            if (mine !== estSeq) return;
            est.textContent = out.high ? `About ${out.low.toLocaleString("en-GB")} to ${out.high.toLocaleString("en-GB")} people can see it.` : "Facebook could not estimate this audience; it may be too small.";
          } catch (e) { if (mine === estSeq) est.textContent = e.status === 400 ? "" : "Could not estimate: " + e.message; }
        }, 700);
      }

      const bind = (id, key, conv) => $(id).addEventListener(id === "goal" || id === "amin" || id === "amax" || id === "gender" ? "change" : "input", () => {
        spec[key] = conv ? conv($(id).value) : $(id).value; changed(); });
      bind("total", "total"); bind("days", "days"); bind("goal", "goal"); bind("gender", "gender");
      bind("amin", "age_min", Number); bind("amax", "age_max", Number);
      $("ig").onchange = () => { spec.instagram = $("ig").checked; changed(); };
      drawPlaces(); drawInterests(); changed();
    }

    function boostCard(b) {
      const r = b.results || {};
      const places = (b.places || []).map((p) => p.type === "salon" ? `${p.radius} miles of the salon` : p.name + (p.radius ? ` +${p.radius} mi` : "")).join(", ");
      const who = `${b.age_min}–${b.age_max === 65 ? "65+" : b.age_max}${b.gender === "all" ? "" : ", " + b.gender}${(b.interests || []).length ? "; into " + b.interests.map((i) => i.name).join(", ") : ""}`;
      return `
        <div class="card boostcard">
          <div class="row"><span class="client">${esc(BOOST_STATUS[b.status] || b.status)}</span><span class="when">${esc(b.summary)}</span></div>
          <dl class="facts">
            <dt>Daily</dt><dd>${esc(money(b.daily_pence))}${b.starts_at ? `, ${esc(new Date(b.starts_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }))} to ${esc(new Date(b.ends_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" }))}` : ""}</dd>
            <dt>Goal</dt><dd>${esc(b.goal_name || "")}</dd>
            <dt>Where</dt><dd>${esc(places)}</dd>
            <dt>Who</dt><dd>${esc(who)}${b.instagram === false ? "; Facebook only" : "; Facebook and Instagram"}</dd>
            <dt>Asked by</dt><dd>${esc(b.requested_by || "")}</dd>
            ${b.decided_by && b.status === "rejected" ? `<dt>Turned down by</dt><dd>${esc(b.decided_by)}</dd>` : ""}
            ${b.given_back_pence ? `<dt>Given back</dt><dd>${esc(money(b.given_back_pence))} unspent, back on the limit</dd>` : ""}
            ${b.note ? `<dt>Note</dt><dd>${esc(b.note)}</dd>` : ""}
            ${b.error ? `<dt>Facebook said</dt><dd>${esc(b.error)}</dd>` : ""}
            ${b.review ? `<dt>Facebook's review</dt><dd>${esc(b.review)}</dd>` : ""}
            ${b.ad_id ? `<dt>Results</dt><dd>${esc(money(Math.round((r.spend || 0) * 100)))} spent · ${(r.reach || 0).toLocaleString("en-GB")} people reached · ${(r.engagement || 0).toLocaleString("en-GB")} likes/comments/shares · ${(r.clicks || 0).toLocaleString("en-GB")} clicks</dd>` : ""}
          </dl>
          <div class="boost-actions" data-b="${esc(b.id)}"></div>
        </div>`;
    }

    // -- list ------------------------------------------------------------

    function card(p) {
      const issue = p.status === "pending" && p.check && p.check.issues && p.check.issues[0] ? p.check.issues[0].what : "";
      return `
        <a class="card post-card" href="#/posts/${encodeURIComponent(p.id)}">
          ${p.media_urls && p.media_urls[0] ? `<img class="thumb" src="${esc(p.media_urls[0])}" alt="">` : `<div class="thumb none"></div>`}
          <div class="post-body">
            <div class="row"><span class="client">${esc(p.author_name || "")}</span><span class="when">${esc(when(p.created_at))}</span></div>
            <div class="tags">${statusTag(p)}${boostTag(p)}</div>
            <p class="snippet">${esc(issue || p.text || "(photos only)")}</p>
          </div>
        </a>`;
    }

    async function list() {
      setTab("posts");
      view.innerHTML = `
        <div class="row-head"><h1>Posts</h1><a class="btn" href="#/posts/new">New post</a></div>
        <p class="small">Everyone's posts and adverts. Open one to boost it. ${isAdmin() ? "Lori-Dee's and Sophie's posts wait for an admin before they go on." : "Your posts go on once Jess, Carmen or Danny approves them."}</p>
        <div id="items"><p class="muted">Loading…</p></div><div id="more"></div>`;
      const box = document.getElementById("items");
      const moreBox = document.getElementById("more");
      let first = true;
      async function load(before) {
        const data = await api("/posts" + (before ? "?before=" + encodeURIComponent(before) : ""));
        if (first) box.innerHTML = "";
        first = false;
        if (!data.posts.length && !box.children.length) box.innerHTML = `<p class="muted">No posts yet.</p>`;
        const waiting = data.posts.filter((p) => p.waiting);
        const rest = data.posts.filter((p) => !p.waiting);
        if (waiting.length) box.insertAdjacentHTML("beforeend", `<h2>Waiting for approval</h2>` + waiting.map(card).join("") + (rest.length ? `<h2>Earlier</h2>` : ""));
        else box.insertAdjacentHTML("beforeend", waiting.map(card).join(""));
        box.insertAdjacentHTML("beforeend", rest.map(card).join(""));
        moreBox.innerHTML = data.next ? `<button class="btn secondary block">Show older</button>` : "";
        if (data.next) moreBox.firstElementChild.onclick = () => load(data.next);
      }
      try { await load(""); } catch (e) { box.innerHTML = `<p class="notice error">Could not load: ${esc(e.message)}</p>`; }
    }

    // -- compose ---------------------------------------------------------

    function compose() {
      setTab("posts");
      const admin = isAdmin();
      view.innerHTML = `
        <p><a href="#/posts">‹ Posts</a></p>
        <h1>New post</h1>
        <p class="small">Goes on The Looking Glass Facebook page. Instagram comes later.${admin ? "" : " Jess, Carmen or Danny approves it first."}</p>

        <h2>1. Photos</h2>
        <div class="thumbs" id="thumbs"></div>
        <label class="btn secondary" id="addlabel">Add photos<input type="file" id="files" accept="image/*" multiple hidden></label>
        <p class="small" id="upmsg" aria-live="polite"></p>

        <h2>2. Write it with AI</h2>
        <div class="writer">
          <label class="field">What is the post about?
            <textarea id="brief" rows="2" placeholder="nails, xmas style post please">${esc(draft.brief)}</textarea></label>
          <label class="field">Whose work is it?
            <select id="artist"><option value="">Not one person / the team</option>
              ${ARTISTS.map((a) => `<option ${draft.artist === a ? "selected" : ""}>${esc(a)}</option>`).join("")}</select></label>
          <button class="btn block" id="suggest">✨ Suggest posts</button>
          <div id="sugs"></div>
          <div id="refine" ${draft.text ? "" : "hidden"}>
            <label class="field">Change the post text below
              <input id="change" type="text" placeholder="shorter, more emojis, add £5 off this week…"></label>
            <button class="btn secondary block" id="rework">Rework it</button>
          </div>
        </div>

        <h2>3. Check and post</h2>
        <label class="field">Post text
          <textarea id="text" rows="12" placeholder="Pick a suggestion above, or write your own">${esc(draft.text)}</textarea></label>
        <label class="tick switch"><input type="checkbox" id="visible" ${draft.visible ? "checked" : ""}> Visible to the public</label>
        <p class="small" id="visnote"></p>
        <label class="tick switch"><input type="checkbox" id="boostOn" ${draft.boostOn ? "checked" : ""}> Boost it (paid advert on Facebook and Instagram)</label>
        <div id="boostbox" ${draft.boostOn ? "" : "hidden"}></div>
        <div id="postmsg"></div>
        <div id="advice"></div>
        <button class="btn block" id="submit">${admin ? "Post to Facebook" : "Send for approval"}</button>
        <p><button class="btn danger block" id="clear">Start again</button></p>`;

      const $ = (id) => document.getElementById(id);
      const keep = () => { draft.brief = $("brief").value; draft.artist = $("artist").value; draft.text = $("text").value; draft.visible = $("visible").checked; };
      ["brief", "artist", "text", "visible"].forEach((id) => $(id).addEventListener("input", keep));
      $("visible").addEventListener("change", () => { keep(); visNote(); });
      function visNote() {
        $("visnote").textContent = $("visible").checked
          ? "Everyone who follows the page will see it."
          : "Off: a hidden test post. It sits on the page but only admins can see it, and an admin can make it visible later.";
      }
      visNote();
      drawThumbs();
      drawSuggestions();
      let editorDrawn = false;
      const showBoost = () => {
        $("boostbox").hidden = !draft.boostOn;
        if (draft.boostOn && !editorDrawn) { boostEditor($("boostbox"), draft.boost); editorDrawn = true; }
        $("submit").textContent = admin ? (draft.boostOn ? "Post and boost" : "Post to Facebook") : "Send for approval";
      };
      $("boostOn").onchange = () => { draft.boostOn = $("boostOn").checked; showBoost(); };
      showBoost();

      $("files").onchange = async (ev) => {
        const files = [...ev.target.files];
        ev.target.value = "";
        const room = MAX_PHOTOS - draft.photos.length;
        if (files.length > room) $("upmsg").textContent = `${MAX_PHOTOS} photos at most; the first ${room} are added.`;
        for (const file of files.slice(0, room)) {
          const item = { id: "", preview: "", busy: true };
          draft.photos.push(item);
          drawThumbs();
          try {
            item.preview = await shrink(file);
            drawThumbs();
            const out = await api("/media", { method: "POST", body: { data: item.preview } });
            item.id = out.id;
          } catch (e) {
            draft.photos.splice(draft.photos.indexOf(item), 1);
            $("upmsg").textContent = "A photo did not upload: " + e.message;
          }
          item.busy = false;
          drawThumbs();
        }
      };

      $("suggest").onclick = () => runWriter({ brief: $("brief").value, artist: $("artist").value });
      $("rework").onclick = () => {
        if (!$("change").value.trim()) { $("change").focus(); return; }
        runWriter({ brief: $("brief").value, artist: $("artist").value, draft: $("text").value, change: $("change").value });
      };

      $("clear").onclick = () => { draft = blank(); compose(); };

      // Post: the checker looks first (about 10-20 s). Nothing found: it goes
      // straight on (a user's post to the admins for approval). Otherwise one
      // short note: change it, or send it anyway.
      $("submit").onclick = async () => {
        keep();
        const msg = $("postmsg");
        $("advice").innerHTML = "";
        if (draft.photos.some((p) => p.busy)) { msg.innerHTML = `<p class="notice">Wait for the photos to finish uploading.</p>`; return; }
        if (!draft.text.trim() && !draft.photos.length) { msg.innerHTML = `<p class="notice error">Write something or add a photo.</p>`; return; }
        const body = { text: draft.text, media: draft.photos.map((p) => p.id), visible: draft.visible, boost: draft.boostOn ? draft.boost : null };
        $("submit").disabled = true;
        msg.innerHTML = `<p class="notice">Checking the post…</p>`;
        let check;
        try { check = await runCheck(body); }
        catch (e) { $("submit").disabled = false; msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; return; }
        if (check.verdict === "warn" || check.verdict === "serious") {
          msg.innerHTML = "";
          const held = !admin;
          $("advice").innerHTML = `
            <div class="notice ${check.verdict === "serious" ? "error" : ""} advice">
              <strong>${check.verdict === "serious" ? "This could get the page in trouble" : "Worth a look before it goes on"}</strong>
              <ul>${check.issues.map((i) => `<li>${esc(i.what)} <em>${esc(i.fix)}</em></li>`).join("")}</ul>
              ${held ? `<p class="small">If you send it as it is, Jess, Carmen or Danny will see this note when they approve it.</p>` : ""}
              <div class="actions"><button class="btn secondary" id="fixit">Change it</button>
                <button class="btn ${check.verdict === "serious" ? "danger" : ""}" id="anyway">${held ? "Send it to them" : "Post anyway"}</button></div>
            </div>`;
          $("fixit").onclick = () => { $("advice").innerHTML = ""; $("submit").disabled = false; $("text").focus(); };
          $("anyway").onclick = () => send(body, check.job);
          return;
        }
        if (check.verdict === "unchecked") msg.innerHTML = `<p class="notice">The checker is not answering; posting without it…</p>`;
        send(body, check.job);
      };

      async function send(body, job) {
        const msg = $("postmsg");
        $("advice").innerHTML = "";
        $("submit").disabled = true;
        msg.innerHTML = `<p class="notice">${!admin ? "Sending it for approval…" : body.boost ? "Posting and starting the advert…" : "Posting to Facebook…"}</p>`;
        try {
          const post = await api("/posts", { method: "POST", body: { ...body, check: job } });
          draft = blank();
          location.hash = "#/posts/" + encodeURIComponent(post.id);
        } catch (e) {
          $("submit").disabled = false;
          if (e.data && e.data.post) { draft = blank(); location.hash = "#/posts/" + encodeURIComponent(e.data.post.id); return; }
          msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`;
        }
      }

      async function runCheck(body) {
        const { job } = await api("/posts/check", { method: "POST", body: { text: body.text, media: body.media } });
        const started = Date.now();
        for (;;) {
          await new Promise((r) => setTimeout(r, 2000));
          const out = await api("/posts/check/" + encodeURIComponent(job));
          if (out.status === "done") return { job, verdict: out.verdict, issues: out.issues || [] };
          if (out.status === "failed") return { job, verdict: "unchecked", issues: [] };
          if (Date.now() - started > 90000) throw new Error("The checker took too long. Try again.");
        }
      }

      function drawThumbs() {
        const box = $("thumbs");
        if (!box) return;
        box.innerHTML = draft.photos.map((p, i) => `
          <div class="thumbwrap">${p.preview ? `<img src="${esc(p.preview)}" alt="Photo ${i + 1}">` : `<div class="thumb none"></div>`}
            ${p.busy ? `<span class="busy">…</span>` : `<button class="remove" data-i="${i}" aria-label="Remove photo ${i + 1}">×</button>`}</div>`).join("");
        box.querySelectorAll(".remove").forEach((b) => b.onclick = () => { draft.photos.splice(Number(b.dataset.i), 1); drawThumbs(); });
        $("addlabel").hidden = draft.photos.length >= MAX_PHOTOS;
      }

      function drawSuggestions() {
        const box = $("sugs");
        if (!box) return;
        box.innerHTML = draft.suggestions.map((s, i) => `
          <div class="card suggestion">
            <div class="row"><span class="client">${esc(s.label || "Suggestion " + (i + 1))}</span></div>
            <p class="sugtext">${esc(s.text)}</p>
            <button class="btn secondary block" data-i="${i}">Use this one</button>
          </div>`).join("");
        box.querySelectorAll("button[data-i]").forEach((b) => b.onclick = () => {
          draft.text = draft.suggestions[Number(b.dataset.i)].text;
          $("text").value = draft.text;
          $("refine").hidden = false;
          $("text").scrollIntoView({ behavior: "smooth", block: "start" });
        });
      }

      async function runWriter(body) {
        keep();
        if (draft.photos.some((p) => p.busy)) { $("sugs").innerHTML = `<p class="notice">Wait for the photos to finish uploading.</p>`; return; }
        if (!body.brief.trim() && !draft.photos.length) { $("brief").focus(); return; }
        const buttons = [$("suggest"), $("rework")];
        buttons.forEach((b) => b.disabled = true);
        $("sugs").innerHTML = `<p class="notice">Writing… this takes about half a minute${draft.photos.length ? " with photos" : ""}.</p>`;
        try {
          const { job } = await api("/posts/suggest", { method: "POST", body: { ...body, media: draft.photos.map((p) => p.id) } });
          const started = Date.now();
          for (;;) {
            await new Promise((r) => setTimeout(r, 2500));
            const out = await api("/posts/suggest/" + encodeURIComponent(job));
            if (out.status === "done") { draft.suggestions = out.suggestions; break; }
            if (out.status === "failed") throw new Error(out.error || "The writer failed");
            if (Date.now() - started > 120000) throw new Error("The writer took too long. Try again.");
          }
          if (body.change && $("change")) $("change").value = "";
          drawSuggestions();
        } catch (e) {
          if ($("sugs")) $("sugs").innerHTML = `<p class="notice error">${esc(e.message)}</p>`;
        }
        buttons.forEach((b) => { if (b) b.disabled = false; });
      }
    }

    // A phone photo is 3-12 MB; Facebook and the AI need far less. Resize on
    // the phone to 2048 px on the long side, JPEG 85%.
    function shrink(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error("could not read the file"));
        reader.onload = () => {
          const img = new Image();
          img.onerror = () => reject(new Error("that file is not a photo this phone can open"));
          img.onload = () => {
            const max = 2048;
            const scale = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
            const canvas = document.createElement("canvas");
            canvas.width = Math.round(img.naturalWidth * scale);
            canvas.height = Math.round(img.naturalHeight * scale);
            canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
            resolve(canvas.toDataURL("image/jpeg", 0.85));
          };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });
    }

    // -- detail ----------------------------------------------------------

    async function detail(id) {
      setTab("posts");
      view.innerHTML = `<p class="muted">Loading…</p>`;
      let p;
      try { p = await api("/posts/" + encodeURIComponent(id)); }
      catch (e) { view.innerHTML = `<p class="notice error">${esc(e.message)}</p><p><a href="#/posts">Back</a></p>`; return; }
      const admin = isAdmin();
      const me = ctx.me();
      const link = fbLink(p.permalink);
      const canDecide = admin && (p.status === "pending" || p.status === "failed");
      const boosts = p.boosts || [];
      const pendingBoost = boosts.find((b) => b.status === "pending");
      const last = boosts[boosts.length - 1];
      const onFacebook = (p.status === "published" || p.status === "hidden") && p.fb_post_id;
      const canBoost = onFacebook;
      view.innerHTML = `
        <div class="detail">
          <p><a href="#/posts">‹ Posts</a></p>
          <h1>Post by ${esc(p.author_name || "the team")}</h1>
          <div class="tags">${statusTag(p)}${boostTag(p)}</div>
          <div id="msg"></div>
          ${(p.media_urls || []).length ? `<div class="gallery">${p.media_urls.map((u) => `<img src="${esc(u)}" alt="">`).join("")}</div>` : ""}
          ${canDecide
            ? `<label class="field">Post text (you can edit it before approving)<textarea id="text" rows="12">${esc(p.text)}</textarea></label>`
            : `<div class="quote">${esc(p.text || "(photos only)")}</div>`}
          <dl class="facts">
            <dt>Sent</dt><dd>${esc(new Date(p.created_at).toLocaleString("en-GB"))}</dd>
            ${p.decided_by ? `<dt>${p.status === "rejected" ? "Turned down by" : "Approved by"}</dt><dd>${esc(p.decided_by)}</dd>` : ""}
            ${p.note ? `<dt>Note</dt><dd>${esc(p.note)}</dd>` : ""}
            ${p.error ? `<dt>Facebook said</dt><dd>${esc(p.error)}</dd>` : ""}
            ${p.check && p.check.issues && p.check.issues.length ? `<dt>The checker said</dt><dd><ul class="plain">${p.check.issues.map((i) => `<li>${esc(i.what)} <em>${esc(i.fix)}</em></li>`).join("")}</ul></dd>` : ""}
          </dl>
          ${link ? `<p><a class="btn secondary block" href="${esc(link)}" target="_blank" rel="noopener">Open on Facebook</a></p>` : ""}
          ${p.status === "pending" && !admin ? `<p class="small">Waiting for Jess, Carmen or Danny to approve it. You can boost it once it is on Facebook.</p>` : ""}
          ${p.status === "hidden" ? `<p class="small">Hidden: on the page but only admins can see it.</p>` : ""}
          ${p.status === "hidden" && admin ? `<p><button class="btn block" id="show">Make it visible to the public</button></p>` : ""}
          ${boosts.length ? `<h2>Adverts</h2>${boosts.slice().reverse().map(boostCard).join("")}` : ""}
          ${canBoost ? `<p><button class="btn ${boosts.length ? "secondary " : ""}block" id="boostbtn">${last ? "Boost again" : "Boost this post"}</button></p><div id="newboost" hidden></div>` : ""}
          ${canDecide ? `
            <label class="tick switch"><input type="checkbox" id="visible" ${p.visible ? "checked" : ""}> Visible to the public</label>
            ${pendingBoost ? `<label class="tick"><input type="checkbox" id="withboost" checked> Boost it as asked (${esc(pendingBoost.summary)}, from ${esc((pendingBoost.requested_by || "their").split(" ")[0])}'s limit)</label>` : ""}
            <div class="actions">
              <button class="btn" id="approve">${p.status === "failed" ? "Try again" : "Approve and post"}</button>
            </div>
            <label class="field">Or turn it down, with a note for ${esc((p.author_name || "them").split(" ")[0])}
              <input id="note" type="text" placeholder="Optional"></label>
            <button class="btn danger" id="reject">Turn it down</button>` : ""}
        </div>`;
      const msg = document.getElementById("msg");
      const act = async (btn, path, body, working) => {
        btn.disabled = true;
        msg.innerHTML = `<p class="notice">${working}</p>`;
        try { await api("/posts/" + encodeURIComponent(p.id) + path, { method: "POST", body }); if (ctx.refreshApprovals) ctx.refreshApprovals(true); detail(p.id); }
        catch (e) { btn.disabled = false; msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
      };
      const show = document.getElementById("show");
      if (show) show.onclick = () => act(show, "/visible", {}, "Making it visible…");
      const approve = document.getElementById("approve");
      const ticked = (id) => { const el = document.getElementById(id); return el ? el.checked : false; };
      if (approve) approve.onclick = () => act(approve, "/approve", { text: document.getElementById("text").value, visible: document.getElementById("visible").checked,
        boost: pendingBoost ? ticked("withboost") : undefined }, "Posting to Facebook…");

      // Each boost card: try again (failed) or stop (live), for whoever asked or an admin.
      view.querySelectorAll(".boost-actions").forEach((box) => {
        const b = boosts.find((x) => x.id === box.dataset.b);
        const path = "/boosts/" + encodeURIComponent(b.id);
        if (!(admin || b.requested_by_fb_id === me.fb_id)) return;
        if (b.status === "failed" && onFacebook) {
          box.innerHTML = `<button class="btn">Try the boost again</button>`;
          box.firstElementChild.onclick = (ev) => act(ev.target, path + "/retry", {}, "Starting the advert…");
        } else if (["review", "running", "problem"].includes(b.status)) {
          box.innerHTML = `<button class="btn danger">Stop this advert now</button><p class="small">What has not been spent goes back on the limit.</p>`;
          box.firstElementChild.onclick = (ev) => act(ev.target, path + "/stop", {}, "Stopping…");
        }
      });

      const boostbtn = document.getElementById("boostbtn");
      if (boostbtn) boostbtn.onclick = () => {
        const box = document.getElementById("newboost");
        const spec = last ? copyBoost(last) : defaultBoost();
        box.hidden = false;
        boostbtn.hidden = true;
        box.innerHTML = `<h2>${last ? "Boost again" : "Boost this post"}</h2><div class="ed"></div>
          <div id="boostmsg"></div><button class="btn block" id="boostgo">Start the advert</button>`;
        boostEditor(box.querySelector(".ed"), spec);
        const go = document.getElementById("boostgo");
        go.onclick = async () => {
          go.disabled = true;
          document.getElementById("boostmsg").innerHTML = `<p class="notice">Starting the advert…</p>`;
          try { await api("/posts/" + encodeURIComponent(p.id) + "/boost", { method: "POST", body: spec }); detail(p.id); }
          catch (e) { go.disabled = false; if (e.status === 502) { detail(p.id); return; } document.getElementById("boostmsg").innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
        };
        box.scrollIntoView({ behavior: "smooth", block: "start" });
      };
      const reject = document.getElementById("reject");
      if (reject) reject.onclick = () => act(reject, "/reject", { note: document.getElementById("note").value }, "Saving…");
    }

    // -- approvals (admins): users' posts and posts Facebook refused --

    async function approvals() {
      setTab("approvals");
      if (!isAdmin()) { location.hash = "#/posts"; return; }
      view.innerHTML = `
        <h1>Approvals</h1>
        <p class="small">Lori-Dee's and Sophie's posts, and posts Facebook refused. Open one to approve, edit or turn it down.</p>
        <div id="items"><p class="muted">Loading…</p></div>`;
      const box = document.getElementById("items");
      try {
        const data = await api("/posts?waiting=1");
        box.innerHTML = data.posts.length ? data.posts.map(card).join("") : `<p class="muted">Nothing waiting. 🎉</p>`;
        if (ctx.refreshApprovals) ctx.refreshApprovals(true);
      } catch (e) { box.innerHTML = `<p class="notice error">Could not load: ${esc(e.message)}</p>`; }
    }

    return { list, compose, detail, approvals };
  };
})();
