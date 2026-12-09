/* Product page: gallery, color/size picker, add-to-cart. */
(function () {
  const variations = JSON.parse(document.getElementById("variation-data").textContent);
  const main = document.getElementById("gallery-main");
  const thumbs = document.querySelectorAll(".gallery-thumbs img");
  const sizesBox = document.querySelector("[data-sizes]");
  const priceEl = document.querySelector("[data-price]");
  const originalEl = document.querySelector("[data-original-price]");
  const stockEl = document.querySelector("[data-stock]");
  const colorNameEl = document.querySelector("[data-color-name]");
  const addBtn = document.getElementById("add-to-cart");
  const badge = document.querySelector("[data-cart-count]");
  let color = null;
  let current = null;

  function showImage(src) {
    const img = main.querySelector("img");
    if (img && src) img.src = src;
    thumbs.forEach((t) => t.classList.toggle("active", t.dataset.src === src));
  }
  thumbs.forEach((t) => t.addEventListener("click", () => showImage(t.dataset.src)));
  main.addEventListener("click", () => main.classList.toggle("zoomed"));
  main.addEventListener("mousemove", (e) => {
    const img = main.querySelector("img");
    if (!img || !main.classList.contains("zoomed")) return;
    const r = main.getBoundingClientRect();
    img.style.transformOrigin = `${((e.clientX - r.left) / r.width) * 100}% ${((e.clientY - r.top) / r.height) * 100}%`;
  });

  function select(variation) {
    current = variation;
    sizesBox.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b._variation === variation));
    if (!variation) return;
    priceEl.textContent = "$" + variation.price;
    originalEl.textContent = variation.original_price ? "$" + variation.original_price : "";
    const out = variation.stock < 1;
    stockEl.textContent = out ? "Out of stock" : variation.stock <= 5 ? `Only ${variation.stock} left` : "In stock";
    stockEl.className = "small mb-3 " + (out ? "text-danger" : "text-success");
    if (addBtn) addBtn.disabled = out;
    if (variation.image_id) {
      const thumb = document.querySelector(`.gallery-thumbs img[data-image-id="${variation.image_id}"]`);
      if (thumb) showImage(thumb.dataset.src);
    }
  }

  function chooseColor(colorId) {
    color = colorId;
    document.querySelectorAll(".color-swatch").forEach((s) => {
      const on = Number(s.dataset.color) === colorId;
      s.classList.toggle("active", on);
      if (on && colorNameEl) colorNameEl.textContent = s.dataset.name;
    });
    sizesBox.innerHTML = "";
    const options = variations.filter((v) => v.color === colorId);
    options.forEach((v) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "btn btn-outline-secondary btn-sm size-btn";
      b.textContent = v.size_name || "One size";
      b.disabled = v.stock < 1;
      b._variation = v;
      b.addEventListener("click", () => select(v));
      sizesBox.appendChild(b);
    });
    select(options.find((v) => v.stock > 0) || options[0] || null);
  }

  document.querySelectorAll(".color-swatch").forEach((s) =>
    s.addEventListener("click", () => chooseColor(Number(s.dataset.color)))
  );
  if (variations.length) {
    const first = variations.find((v) => v.stock > 0) || variations[0];
    chooseColor(first.color);
  }

  if (addBtn) {
    addBtn.addEventListener("click", async () => {
      if (!current) return;
      addBtn.disabled = true;
      const body = new URLSearchParams({ color: current.color ?? "", size: current.size ?? "" });
      try {
        const res = await fetch(addBtn.dataset.url, {
          method: "POST",
          headers: { "X-CSRFToken": window.csrfToken(), "Content-Type": "application/x-www-form-urlencoded" },
          body,
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Could not add to cart");
        addBtn.innerHTML = '<i class="fa-solid fa-check"></i> Added';
        if (badge) badge.textContent = Number(badge.textContent) + 1;
        setTimeout(() => (addBtn.innerHTML = '<i class="fa-solid fa-cart-plus"></i> Add to cart'), 1500);
      } catch (err) {
        alert(err.message);
      } finally {
        addBtn.disabled = current && current.stock < 1;
      }
    });
  }
})();
