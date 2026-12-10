// TLG Team, posts (plan job 22, stage 2): photos and text, the AI writer,
// approvals, publishing to the Facebook Page. app.js calls window.TLGPosts(ctx)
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

  window.TLGPosts = function (ctx) {
    const { api, esc, when, setTab } = ctx;
    const view = ctx.view;
    // The post being written survives a trip to another tab and back.
    let draft = blank();

    function blank() { return { photos: [], brief: "", artist: "", text: "", visible: false, suggestions: [] }; }
    const isAdmin = () => ctx.me().role === "admin";
    const fbLink = (url) => /^https:\/\/(www\.|m\.|business\.)?facebook\.com\//.test(url || "") ? url : "";

    function statusTag(p) { return `<span class="tag post-${esc(p.status)}">${esc(STATUS[p.status] || p.status)}</span>`; }

    // -- list ------------------------------------------------------------

    async function list() {
      setTab("posts");
      view.innerHTML = `
        <div class="row-head"><h1>Posts</h1><a class="btn" href="#/posts/new">New post</a></div>
        <p class="small">${isAdmin() ? "Everyone's posts. Lori-Dee's and Sophie's wait here for an admin." : "Your posts. Jess, Carmen or Danny approve them before they go on Facebook."}</p>
        <div id="items"><p class="muted">Loading…</p></div><div id="more"></div>`;
      const box = document.getElementById("items");
      const moreBox = document.getElementById("more");
      let first = true;
      async function load(before) {
        const data = await api("/posts" + (before ? "?before=" + encodeURIComponent(before) : ""));
        if (first) box.innerHTML = "";
        first = false;
        if (!data.posts.length && !box.children.length) box.innerHTML = `<p class="muted">No posts yet.</p>`;
        const waiting = data.posts.filter((p) => p.status === "pending");
        const rest = data.posts.filter((p) => p.status !== "pending");
        const card = (p) => `
          <a class="card post-card" href="#/posts/${encodeURIComponent(p.id)}">
            ${p.media_urls && p.media_urls[0] ? `<img class="thumb" src="${esc(p.media_urls[0])}" alt="">` : `<div class="thumb none"></div>`}
            <div class="post-body">
              <div class="row"><span class="client">${esc(p.author_name || "")}</span><span class="when">${esc(when(p.created_at))}</span></div>
              <div class="tags">${statusTag(p)}</div>
              <p class="snippet">${esc(p.text || "(photos only)")}</p>
            </div>
          </a>`;
        if (waiting.length && isAdmin()) box.insertAdjacentHTML("beforeend", `<h2>For approval</h2>` + waiting.map(card).join("") + (rest.length ? `<h2>Earlier</h2>` : ""));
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
        <p class="small">Goes on The Looking Glass Facebook page. Instagram comes later.</p>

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
        <div id="postmsg"></div>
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

      $("submit").onclick = async () => {
        keep();
        const msg = $("postmsg");
        if (draft.photos.some((p) => p.busy)) { msg.innerHTML = `<p class="notice">Wait for the photos to finish uploading.</p>`; return; }
        if (!draft.text.trim() && !draft.photos.length) { msg.innerHTML = `<p class="notice error">Write something or add a photo.</p>`; return; }
        $("submit").disabled = true;
        msg.innerHTML = `<p class="notice">${admin ? "Posting to Facebook…" : "Sending…"}</p>`;
        try {
          const post = await api("/posts", { method: "POST", body: { text: draft.text, media: draft.photos.map((p) => p.id), visible: draft.visible } });
          draft = blank();
          location.hash = "#/posts/" + encodeURIComponent(post.id);
        } catch (e) {
          $("submit").disabled = false;
          if (e.data && e.data.post) { draft = blank(); location.hash = "#/posts/" + encodeURIComponent(e.data.post.id); return; }
          msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`;
        }
      };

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
      const link = fbLink(p.permalink);
      const canDecide = admin && (p.status === "pending" || p.status === "failed");
      view.innerHTML = `
        <div class="detail">
          <p><a href="#/posts">‹ Posts</a></p>
          <h1>Post by ${esc(p.author_name || "the team")}</h1>
          <div class="tags">${statusTag(p)}</div>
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
          </dl>
          ${link ? `<p><a class="btn secondary block" href="${esc(link)}" target="_blank" rel="noopener">Open on Facebook</a></p>` : ""}
          ${p.status === "hidden" ? `<p class="small">Hidden: on the page but only admins can see it.</p>` : ""}
          ${p.status === "hidden" && admin ? `<p><button class="btn block" id="show">Make it visible to the public</button></p>` : ""}
          ${canDecide ? `
            <label class="tick switch"><input type="checkbox" id="visible" ${p.visible ? "checked" : ""}> Visible to the public</label>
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
        try { await api("/posts/" + encodeURIComponent(p.id) + path, { method: "POST", body }); detail(p.id); }
        catch (e) { btn.disabled = false; msg.innerHTML = `<p class="notice error">${esc(e.message)}</p>`; }
      };
      const show = document.getElementById("show");
      if (show) show.onclick = () => act(show, "/visible", {}, "Making it visible…");
      const approve = document.getElementById("approve");
      if (approve) approve.onclick = () => act(approve, "/approve", { text: document.getElementById("text").value, visible: document.getElementById("visible").checked }, "Posting to Facebook…");
      const reject = document.getElementById("reject");
      if (reject) reject.onclick = () => act(reject, "/reject", { note: document.getElementById("note").value }, "Saving…");
    }

    return { list, compose, detail };
  };
})();
