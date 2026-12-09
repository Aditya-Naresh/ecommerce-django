/* Search-as-you-type for the navbar search box. */
(function () {
  const input = document.querySelector("[data-suggest-url]");
  const list = document.getElementById("search-suggestions");
  if (!input || !list) return;
  let timer, controller, active = -1;

  function close() {
    list.classList.remove("show");
    input.setAttribute("aria-expanded", "false");
    active = -1;
  }
  function highlight(i) {
    const items = list.querySelectorAll("a");
    items.forEach((a, n) => a.classList.toggle("active", n === i));
    active = i;
  }
  async function fetchSuggestions() {
    const q = input.value.trim();
    if (q.length < 2) return close();
    if (controller) controller.abort();
    controller = new AbortController();
    try {
      const res = await fetch(`${input.dataset.suggestUrl}?q=${encodeURIComponent(q)}`, { signal: controller.signal });
      const { results } = await res.json();
      list.replaceChildren(...results.map((r) => {
        const li = document.createElement("li");
        const a = document.createElement("a");
        a.className = "dropdown-item d-flex justify-content-between gap-3";
        a.href = r.url;
        a.setAttribute("role", "option");
        const name = document.createElement("span");
        name.textContent = r.name;
        const brand = document.createElement("small");
        brand.className = "text-muted";
        brand.textContent = r.brand;
        a.append(name, brand);
        li.append(a);
        return li;
      }));
      const open = results.length > 0;
      list.classList.toggle("show", open);
      input.setAttribute("aria-expanded", String(open));
      active = -1;
    } catch (e) {
      if (e.name !== "AbortError") close();
    }
  }
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(fetchSuggestions, 200); });
  input.addEventListener("keydown", (e) => {
    const items = list.querySelectorAll("a");
    if (!list.classList.contains("show") || !items.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); highlight((active + 1) % items.length); }
    else if (e.key === "ArrowUp") { e.preventDefault(); highlight((active - 1 + items.length) % items.length); }
    else if (e.key === "Enter" && active >= 0) { e.preventDefault(); window.location = items[active].href; }
    else if (e.key === "Escape") close();
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search-form")) close(); });
})();
