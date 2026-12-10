// Progressive enhancement only: the page works fully without JavaScript.
(function () {
  "use strict";

  // Move focus to errors or the confirmation message after a submit,
  // so screen reader and keyboard users land on the result.
  var target = document.getElementById("error-summary") || document.getElementById("messages");
  if (target) { target.focus(); }

  // Ask before destructive actions.
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      if (!window.confirm(form.getAttribute("data-confirm"))) { e.preventDefault(); }
    });
  });

  // Show only the fields that apply to the chosen connection type.
  document.querySelectorAll(".cal-form").forEach(function (form) {
    var radios = form.querySelectorAll('input[name="kind"]');
    var urlHint = form.querySelector('input[name="url"]');
    function sync() {
      var kind = (form.querySelector('input[name="kind"]:checked') || {}).value || "ics";
      form.querySelectorAll(".kind-group").forEach(function (g) {
        g.hidden = g.getAttribute("data-kind") !== kind;
      });
      if (urlHint) {
        var label = form.querySelector('label[for="' + urlHint.id + '"]');
        if (label) { label.textContent = kind === "caldav" ? "CalDAV server (optional)" : "Calendar link"; }
      }
    }
    radios.forEach(function (r) { r.addEventListener("change", sync); });
    sync();
  });

  // Keep status and preview current without reloading the page.
  var img = document.getElementById("preview-img");
  var fields = {
    status: document.getElementById("st-status"),
    last_sync: document.getElementById("st-sync"),
    last_display: document.getElementById("st-display")
  };
  var desc = document.getElementById("preview-desc");
  var problems = document.getElementById("st-problems");

  function esc(s) {
    var d = document.createElement("div"); d.textContent = s; return d.innerHTML;
  }

  function poll() {
    fetch("api/status", { credentials: "same-origin", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (s) {
        if (!s) { return; }
        Object.keys(fields).forEach(function (k) {
          if (fields[k] && fields[k].textContent !== s[k]) { fields[k].textContent = s[k]; }
        });
        if (img && String(s.preview_version) !== img.getAttribute("data-version")) {
          img.setAttribute("data-version", s.preview_version);
          img.src = "preview.png?v=" + s.preview_version;
          if (desc) { desc.textContent = s.description; }
        }
        if (problems) {
          var html = "";
          if (s.display_error) { html += '<p class="msg msg-error"><span class="visually-hidden">Error: </span>Display: ' + esc(s.display_error) + "</p>"; }
          if (s.weather_error) { html += '<p class="msg msg-error"><span class="visually-hidden">Error: </span>Weather: ' + esc(s.weather_error) + "</p>"; }
          Object.keys(s.errors || {}).forEach(function (name) {
            html += '<p class="msg msg-error"><span class="visually-hidden">Error: </span>' + esc(name) + ": " + esc(s.errors[name]) + "</p>";
          });
          // Only touch the live region when the text really changes, so it isn't re-announced.
          if (problems.getAttribute("data-last") === null) { problems.setAttribute("data-last", html); }
          if (problems.getAttribute("data-last") !== html) {
            problems.setAttribute("data-last", html);
            problems.innerHTML = html;
          }
        }
      })
      .catch(function () {});
  }
  setInterval(poll, 8000);
})();
