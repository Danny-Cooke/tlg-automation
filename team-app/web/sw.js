// TLG Team service worker: shows the bot's hand-overs as notifications and
// opens the right one when tapped. No offline caching: the app is only
// useful online, and a stale copy would hide a new deploy.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { body: event.data && event.data.text() }; }
  const title = data.title || "TLG";
  // Admins: the approvals count on the app icon.
  if (typeof data.approvals === "number" && self.navigator && "setAppBadge" in self.navigator) {
    (data.approvals ? self.navigator.setAppBadge(data.approvals) : self.navigator.clearAppBadge()).catch(() => {});
  }
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || "",
    tag: data.tag || undefined,
    icon: "/icons/icon-192.png",
    badge: "/icons/icon-192.png",
    data: { url: data.url || "/#/" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/#/";
  event.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of all) {
      if ("focus" in client) {
        await client.focus();
        if ("navigate" in client) { try { await client.navigate(url); } catch (e) { client.postMessage({ open: url }); } }
        return;
      }
    }
    await self.clients.openWindow(url);
  })());
});
