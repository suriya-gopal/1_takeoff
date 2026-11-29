// Site-wide behaviour: waiting state for AI forms, offline cache housekeeping, service worker.

// 1. Any <form data-wait> shows its ".wait-note" and ignores a second tap after the first submit.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!form.matches || !form.matches("form[data-wait]")) return;
  if (form.classList.contains("is-waiting")) {
    event.preventDefault();
    return;
  }
  form.classList.add("is-waiting");
});
// Coming back with the browser's Back button must not leave the form stuck in its waiting state.
window.addEventListener("pageshow", function (event) {
  if (!event.persisted) return;
  document.querySelectorAll("form.is-waiting").forEach(function (f) { f.classList.remove("is-waiting"); });
});

// 2. The service worker stores trip pages for offline use. Signing out clears them so the next
//    person on this phone cannot open them.
document.addEventListener("submit", function (event) {
  if (!event.target.matches || !event.target.matches("form[data-logout]")) return;
  if (navigator.serviceWorker && navigator.serviceWorker.controller) {
    navigator.serviceWorker.controller.postMessage("clear-pages");
  }
});

// 3. Register the service worker (needs HTTPS, or localhost).
if ("serviceWorker" in navigator) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js").catch(function () { /* offline mode is optional */ });
  });
}

// 4. Phone menu: the hamburger opens a drawer over the current page and closes it again. Tapping the dimmed
//    area or pressing Esc also closes it. Without this script the hamburger is a plain link to /more/.
(function () {
  var toggle = document.querySelector("[data-menu-toggle]");
  var drawer = document.getElementById("menu-drawer");
  if (!toggle || !drawer) return;

  function setOpen(open) {
    drawer.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  }
  toggle.addEventListener("click", function (event) {
    event.preventDefault();
    setOpen(drawer.hidden);
  });
  drawer.addEventListener("click", function (event) {
    if (event.target.closest("[data-menu-close]")) setOpen(false);
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !drawer.hidden) { setOpen(false); toggle.focus(); }
  });
  // Coming back with the Back button must not show the menu still open.
  window.addEventListener("pageshow", function () { setOpen(false); });
})();

// 5. Account menu (desktop): the avatar opens a small panel. A click elsewhere or Esc closes it.
(function () {
  var account = document.querySelector("[data-account]");
  if (!account) return;
  document.addEventListener("click", function (event) {
    if (account.open && !account.contains(event.target)) account.open = false;
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && account.open) { account.open = false; account.querySelector("summary").focus(); }
  });
})();

// 6. Home rows (desktop): the two arrows beside a row's title scroll that row. An arrow is disabled when the row
//    cannot go further that way. The arrows are hidden on phones, where the row is swiped.
(function () {
  function rowOf(button) { return button.closest(".row-head").nextElementSibling; }
  function refresh(head) {
    var row = head.nextElementSibling;
    if (!row) return;
    var prev = head.querySelector("[data-row-prev]"), next = head.querySelector("[data-row-next]");
    head.classList.toggle("no-scroll", row.scrollWidth <= row.clientWidth + 1);  // nothing to scroll: hide the arrows
    prev.disabled = row.scrollLeft <= 1;
    next.disabled = row.scrollLeft + row.clientWidth >= row.scrollWidth - 1;
  }
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-row-prev], [data-row-next]");
    if (!button) return;
    var row = rowOf(button);
    var step = row.clientWidth * 0.8 * (button.hasAttribute("data-row-prev") ? -1 : 1);
    row.scrollBy({ left: step, behavior: "smooth" });
  });
  document.querySelectorAll(".row-head").forEach(function (head) {
    var row = head.nextElementSibling;
    if (!row || !head.querySelector("[data-row-prev]")) return;
    row.addEventListener("scroll", function () { refresh(head); }, { passive: true });
    window.addEventListener("resize", function () { refresh(head); });
    refresh(head);
  });
})();

// 7. Long trip lists on phones: show six cards, then "See more". Without JavaScript every card shows, and
//    lists.css only hides cards on narrow screens, so desktops are unaffected.
(function () {
  document.querySelectorAll("[data-see-more]").forEach(function (list) {
    var extra = list.children.length - 6;
    if (extra < 1) return;
    list.classList.add("see-more-closed");
    var button = document.createElement("button");
    button.type = "button";
    button.className = "btn secondary see-more";
    button.textContent = "See " + extra + " more";
    button.addEventListener("click", function () {
      list.classList.remove("see-more-closed");
      button.remove();
    });
    list.after(button);
  });
})();
