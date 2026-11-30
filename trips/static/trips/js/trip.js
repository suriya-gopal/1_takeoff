// Trip page: switch tabs without reloading. Without this script the tab links still work (they reload with ?tab=).
(function () {
  var strip = document.getElementById("trip-tabs");
  if (!strip) return;
  var links = strip.querySelectorAll("a[data-tab]");
  var panels = document.querySelectorAll("[data-panel]");

  function show(name, push) {
    var found = false;
    panels.forEach(function (p) { if (p.dataset.panel === name) found = true; });
    if (!found) return;
    panels.forEach(function (p) { p.hidden = p.dataset.panel !== name; });
    links.forEach(function (a) {
      var on = a.dataset.tab === name;
      a.classList.toggle("on", on);
      if (on) { a.setAttribute("aria-current", "page"); } else { a.removeAttribute("aria-current"); }
    });
    if (push) history.replaceState(null, "", "?tab=" + name);
    centreActive();
  }

  // Scroll the strip sideways (not the page) so the open tab is always visible.
  function centreActive() {
    var active = strip.querySelector("a.on");
    if (active) strip.scrollLeft = active.offsetLeft - (strip.clientWidth - active.offsetWidth) / 2;
  }

  links.forEach(function (a) {
    a.addEventListener("click", function (event) {
      event.preventDefault();
      show(a.dataset.tab, true);
      window.scrollTo(0, 0);
    });
  });

  centreActive();

  // A link to one section (?tab=days) should show that section, not the photo and ticket above it.
  var wanted = new URLSearchParams(location.search).get("tab");
  if (wanted && wanted !== "overview" && !location.hash) strip.scrollIntoView();

  // A link ending in #days (for example after saving a draft) opens the Days tab.
  if (location.hash === "#days" && !/[?&]tab=/.test(location.search)) show("days", false);
})();

// "Copy share link" copies the address; if the browser refuses, the link opens as usual.
document.querySelectorAll("a[data-copy-link]").forEach(function (link) {
  link.addEventListener("click", function (event) {
    if (!navigator.clipboard) return;
    event.preventDefault();
    navigator.clipboard.writeText(link.href)
      .then(function () { window.takeoffToast("Link copied.", "success"); })
      .catch(function () { location.href = link.href; });
  });
});

// The "?" beside a place shows its warning on hover or press, without opening the row, and hides once the pointer leaves.
document.querySelectorAll(".tip").forEach(function (tip) {
  tip.addEventListener("click", function (event) { event.preventDefault(); tip.focus(); });
  tip.addEventListener("mouseleave", function () { tip.blur(); });
  tip.addEventListener("keydown", function (event) { if (event.key === "Enter" || event.key === " ") event.preventDefault(); });
});
// Also close it when the pointer is anywhere else or the page moves (touch screens send no "mouse left").
function closeTip(event) {
  var open = document.activeElement;
  if (open && open.classList.contains("tip") && !open.contains(event.target)) open.blur();
}
["pointermove", "pointerdown", "scroll"].forEach(function (name) { document.addEventListener(name, closeTip, { passive: true }); });
