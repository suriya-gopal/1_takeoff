// Plan-a-trip form: shows one step at a time, adds the - / + buttons and the seats toggle.
// Without this file the form still works: all three steps are shown and one button saves the trip.
(function () {
  var form = document.getElementById("plan-form");
  if (!form) return;
  var steps = Array.prototype.slice.call(form.querySelectorAll(".plan-step"));
  var bars = form.querySelectorAll(".plan-bars span");
  var label = form.querySelector("[data-step-label]");
  var back = form.querySelector("[data-back]");
  var next = form.querySelector("[data-next]");
  var submit = form.querySelector("[data-submit]");
  var current = 0;

  function show(n) {
    current = n;
    steps.forEach(function (s, i) { s.classList.toggle("current", i === n); });
    bars.forEach(function (b, i) { b.classList.toggle("on", i <= n); });
    label.textContent = "Step " + (n + 1) + " of " + steps.length;
    back.hidden = n === 0;
    next.hidden = n === steps.length - 1;
    submit.hidden = n !== steps.length - 1;
    window.scrollTo(0, 0);
  }

  // A step may only be left when its own fields are valid (the browser shows its message).
  function stepIsValid() {
    var fields = steps[current].querySelectorAll("input, select");
    for (var i = 0; i < fields.length; i++) {
      if (!fields[i].checkValidity()) { fields[i].reportValidity(); return false; }
    }
    return true;
  }

  form.classList.add("steps");
  next.addEventListener("click", function () { if (stepIsValid()) show(current + 1); });
  back.addEventListener("click", function () { show(current - 1); });
  // Pressing Enter in a field moves on instead of saving too early.
  form.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target.tagName === "INPUT" && current < steps.length - 1) {
      e.preventDefault();
      next.click();
    }
  });
  // The server's error messages sit next to their field: open the first step that has one.
  var firstError = form.querySelector(".errorlist");
  var start = firstError ? steps.indexOf(firstError.closest(".plan-step")) : 0;
  show(start < 0 ? 0 : start);
  window.scrollTo(0, 0);

  // - / + buttons around a number box.
  form.querySelectorAll("[data-stepper]").forEach(function (box) {
    var input = box.querySelector("input");
    function change(by) {
      var min = parseInt(input.min || "0", 10);
      input.value = Math.max(min, (parseInt(input.value, 10) || 0) + by);
    }
    [["-", -1, "Fewer"], ["+", 1, "More"]].forEach(function (b) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = b[0] === "-" ? "−" : "+";
      btn.setAttribute("aria-label", b[2]);
      btn.addEventListener("click", function () { change(b[1]); });
      box.insertBefore(btn, b[1] < 0 ? input : null);
    });
  });

  var stops = ["id_stop_1", "id_stop_2", "id_stop_3"].map(function (id) { return document.getElementById(id); });

  // Show one city box; "Add another city" reveals the next. Without JavaScript all three are there.
  var more = document.createElement("button");
  more.type = "button";
  more.className = "add-city";
  more.textContent = "+ Add another city";
  var extra = stops.slice(1);
  extra.forEach(function (s) { s.hidden = !s.value && !(s.nextElementSibling && s.nextElementSibling.matches(".errorlist")); });
  function syncMore() { more.hidden = extra.every(function (s) { return !s.hidden; }); }
  more.addEventListener("click", function () {
    var next = extra.filter(function (s) { return s.hidden; })[0];
    next.hidden = false;
    next.focus();
    syncMore();
  });
  stops[0].parentNode.appendChild(more);
  syncMore();

  // The seats box only matters when the trip is posted for companions.
  var companions = document.getElementById("id_looking_for_companions");
  var seats = form.querySelector("[data-seats]");
  function syncSeats() { seats.hidden = !companions.checked; }
  companions.addEventListener("change", syncSeats);
  syncSeats();
})();
