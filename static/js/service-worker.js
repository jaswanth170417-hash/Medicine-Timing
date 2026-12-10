self.addEventListener("push", event => {
  let alert = {};
  try { alert = event.data?.json() || {}; } catch {}
  event.waitUntil(self.registration.showNotification(alert.title || "Medicine Timing", {
    body:alert.body || "Open Medicine Timing to view your reminder.",
    icon:"/static/images/mark.svg", tag:alert.tag, data:{url:alert.url || "/notifications/"},
  }));
});
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || "/notifications/", self.location.origin);
  if (url.origin === self.location.origin) event.waitUntil(clients.openWindow(url.href));
});
