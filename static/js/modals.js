// Opens links marked data-modal in a Bootstrap pop-up and submits their forms without leaving the page.
(function () {
  var modalEl = document.getElementById("appModal");
  if (!modalEl || !window.bootstrap) return;
  var content = modalEl.querySelector(".modal-content");
  var modal = new bootstrap.Modal(modalEl);
  var headers = { "X-Requested-With": "XMLHttpRequest" };

  function message(title, text) {
    content.innerHTML =
      '<div class="modal-header"><h2 class="modal-title fs-5"></h2>' +
      '<button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div>' +
      '<div class="modal-body"></div>' +
      '<div class="modal-footer"><button type="button" class="btn btn-outline-secondary" data-bs-dismiss="modal">Close</button></div>';
    content.querySelector(".modal-title").textContent = title;
    content.querySelector(".modal-body").textContent = text;
  }

  // Returns true when the response was handled (redirect, error) and false when it holds pop-up HTML.
  async function handle(response) {
    if (response.redirected && response.url.indexOf("/login") !== -1) {
      window.location.href = response.url; // session expired
      return true;
    }
    if (response.status === 403) {
      message("Not allowed", "Your account doesn't have permission to do that.");
      return true;
    }
    if (response.status === 404) {
      message("Not found", "That record no longer exists or can't be changed.");
      return true;
    }
    if (!response.ok) {
      message("Something went wrong", "Please try again.");
      return true;
    }
    if ((response.headers.get("content-type") || "").indexOf("application/json") !== -1) {
      var data = await response.json();
      if (data.redirect) window.location.href = data.redirect;
      else window.location.reload();
      return true;
    }
    return false;
  }

  function show(html) {
    content.innerHTML = html;
    var first = content.querySelector(".is-invalid, input:not([type=hidden]), select, textarea");
    if (first) first.focus();
  }

  async function load(url) {
    content.innerHTML = '<div class="modal-body py-5 text-center text-muted">Loading…</div>';
    modal.show();
    try {
      var response = await fetch(url, { headers: headers, credentials: "same-origin" });
      if (!(await handle(response))) show(await response.text());
    } catch (e) {
      message("Connection problem", "Check your connection and try again.");
    }
  }

  async function submit(form) {
    var buttons = form.querySelectorAll("[type=submit]");
    buttons.forEach(function (b) { b.disabled = true; });
    try {
      var response = await fetch(form.getAttribute("action") || window.location.href, {
        method: "POST", body: new FormData(form), headers: headers, credentials: "same-origin",
      });
      if (!(await handle(response))) show(await response.text()); // validation errors stay in the pop-up
    } catch (e) {
      message("Connection problem", "Check your connection and try again.");
    }
  }

  document.addEventListener("click", function (e) {
    var link = e.target.closest("a[data-modal]");
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    load(link.href);
  });

  modalEl.addEventListener("submit", function (e) {
    e.preventDefault();
    submit(e.target);
  });
})();