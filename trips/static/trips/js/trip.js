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

  // A link ending in #days (for example after saving a draft) opens the Days tab.
  if (location.hash === "#days" && !/[?&]tab=/.test(location.search)) show("days", false);
})();
