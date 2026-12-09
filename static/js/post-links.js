/* Links marked with `data-post` perform a CSRF-protected POST instead of a GET.
   Optional `data-confirm="Question?"` asks first. */
(function () {
  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  window.csrfToken = csrfToken;

  document.addEventListener("click", function (event) {
    const link = event.target.closest("a[data-post]");
    if (!link) return;
    event.preventDefault();
    if (link.dataset.confirm && !window.confirm(link.dataset.confirm)) return;
    const form = document.createElement("form");
    form.method = "post";
    form.action = link.getAttribute("href");
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = "csrfmiddlewaretoken";
    input.value = csrfToken();
    form.appendChild(input);
    document.body.appendChild(form);
    form.submit();
  });
})();
