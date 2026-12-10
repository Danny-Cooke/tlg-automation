// The install page (team.tlg-beauty.co.uk/install): shows the right way to
// install the TLG app for the phone in hand. Android/Chrome gets a real
// Install button (Chrome builds an app that sits in the app drawer); iPhone
// gets the Add to Home Screen steps, since Apple allows no other way outside
// the App Store; in-app browsers are sent to Safari or Chrome; a computer
// gets the QR code.
(function () {
  "use strict";

  const ua = navigator.userAgent;
  const show = (id) => { const el = document.getElementById(id); if (el) el.hidden = false; };
  const isIOS = /iphone|ipad|ipod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const isAndroid = /android/i.test(ua);
  const inApp = /FBAN|FBAV|FB_IAB|Instagram|WhatsApp|Line\/|Snapchat|; wv\)/i.test(ua);
  const iosNotSafari = isIOS && /CriOS|FxiOS|EdgiOS|OPiOS/i.test(ua);
  const standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const pageUrl = location.origin + "/install";

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});

  if (standalone) { show("installed"); return; }

  if (inApp || iosNotSafari) {
    show("wrong-browser");
    if (isAndroid) {
      show("wrong-android");
      document.getElementById("open-chrome").href =
        "intent://" + location.host + "/install#Intent;scheme=https;package=com.android.chrome;end";
    } else {
      show("wrong-ios");
    }
    document.getElementById("copy-link").onclick = async () => {
      const out = document.getElementById("copied");
      try { await navigator.clipboard.writeText(pageUrl); out.textContent = "Copied: " + pageUrl; }
      catch (e) { out.textContent = pageUrl; }
    };
    return;
  }

  if (isIOS) { show("iphone"); return; }

  if (isAndroid) {
    show("android");
    const btn = document.getElementById("install-btn");
    let prompt = null;
    // Chrome fires this when the app can be installed. If it never comes
    // (already installed, or another browser), the manual steps show.
    const fallback = setTimeout(() => show("android-manual"), 2500);
    window.addEventListener("beforeinstallprompt", (ev) => {
      ev.preventDefault();
      prompt = ev;
      clearTimeout(fallback);
      btn.hidden = false;
    });
    btn.onclick = async () => {
      if (!prompt) return;
      prompt.prompt();
      const choice = await prompt.userChoice;
      prompt = null;
      btn.hidden = true;
      if (choice.outcome !== "accepted") show("android-manual");
    };
    window.addEventListener("appinstalled", () => { btn.hidden = true; show("android-done"); });
    return;
  }

  document.getElementById("page-url").textContent = pageUrl.replace(/^https:\/\//, "");
  show("desktop");
})();
