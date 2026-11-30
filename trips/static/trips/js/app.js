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

// 4. Home rows (desktop): the two arrows beside a row's title scroll that row. An arrow is disabled when the row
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

// 5. Long trip lists on phones: show six cards, then "See more". Without JavaScript every card shows, and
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

// 6. Confirmations ("Request sent.", "Trip not saved...") float over the page and leave after a few seconds.
//    Without JavaScript they stay at the top of the page. Failures stay longer than successes.
(function () {
  function expire(note) {
    var stay = note.classList.contains("error") ? 7000 : note.classList.contains("info") ? 8000 : 4000;
    note.addEventListener("click", function () { note.remove(); });
    setTimeout(function () { note.remove(); }, stay);
  }
  document.querySelectorAll("[data-toast]").forEach(function (box) {
    box.classList.add("toast");
    box.querySelectorAll(".flash").forEach(expire);
  });
  // For actions that do not reload the page.
  window.takeoffToast = function (text, kind) {
    var box = document.querySelector(".toast.live");
    if (!box) {
      box = document.createElement("div");
      box.className = "flash-messages toast live";
      box.setAttribute("aria-hidden", "true");  // the page's own status line already reads it out
      document.body.appendChild(box);
    }
    var note = document.createElement("p");
    note.className = "flash " + kind;
    note.textContent = text;
    box.replaceChildren(note);
    expire(note);
  };
})();

// A question box grows with its text, and Enter sends it (Shift+Enter starts a new line).
function grow(box) { box.style.height = "auto"; box.style.height = box.scrollHeight + 2 + "px"; }
document.querySelectorAll("textarea[data-grow]").forEach(function (box) {
  if (box.value) grow(box);
  box.addEventListener("input", function () { grow(box); });
  box.addEventListener("keydown", function (event) {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    box.form.requestSubmit();
  });
});
