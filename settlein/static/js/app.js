/* SettleIn Bachelor Portal App Logic */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const cat = document.body.dataset.cat;

const api = async (u, o) => {
  const r = await fetch(u, o);
  if (r.status === 401) {
    location.href = "login.html";
    throw new Error("Unauthorized");
  }
  return r.json();
};
const post = (u, b) =>
  api(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b || {}) });

const imgFor = c => (c === "places" || c === "services" ? `images/${c}.svg` : `images/${c}.png`);
const priceTxt = i => (i.price ? `Rs ${Number(i.price).toLocaleString()}/${i.unit || "month"}` : "Free / Nearby");

let currentUser = null;
let loadedItems = [];

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function showToast(msg, isErr = false) {
  let t = $("#siToast");
  if (!t) {
    document.body.insertAdjacentHTML("beforeend", `<div id="siToast" class="si-toast"></div>`);
    t = $("#siToast");
  }
  t.textContent = msg;
  t.className = "si-toast show" + (isErr ? " err" : "");
  clearTimeout(showToast.t);
  showToast.t = setTimeout(() => (t.className = "si-toast"), 3000);
}

const itemCard = i => `
  <div class="item" data-id="${i.id}">
    <img src="${imgFor(i.cat)}" alt="${esc(i.name)}">
    <div class="ib">
      <div class="ib-head">
        <h3>${esc(i.name)}</h3>
        ${i.owner_id ? `<span class="v-pill">✓ Verified Owner</span>` : `<span class="v-pill muted">Pune Guide</span>`}
      </div>
      <p>${esc(i.info)}</p>
      <p class="loc-line">📍 ${esc(i.area)}, Pune ${i.address ? "• " + esc(i.address) : ""}</p>
      ${i.timings ? `<p class="loc-line">🕒 ${esc(i.timings)}</p>` : ""}
      <div class="ib-meta">
        <b>${priceTxt(i)}</b>
        <span class="st">★ ${Number(i.rating || 4.2).toFixed(1)} (${i.review_count || 0})</span>
      </div>
      <div class="ib-actions">
        <button type="button" class="act-btn map-btn" onclick="viewOnMap(${i.id})">🗺️ View on OpenMap</button>
        <button type="button" class="act-btn enq-btn" onclick="openEnquiryModal(${i.id})">✉️ Enquire</button>
        <button type="button" class="act-btn rev-btn" onclick="openReviewsModal(${i.id})">⭐ Reviews</button>
      </div>
    </div>
    <button class="hrt ${i.is_saved ? "saved" : ""}" title="Save" onclick="toggleSave(${i.id}, this)">${i.is_saved ? "♥" : "♡"}</button>
  </div>`;

const popCard = i => `
  <div class="pc" onclick="openReviewsModal(${i.id})" style="cursor:pointer">
    <img src="${imgFor(i.cat)}" alt="${esc(i.name)}">
    <div>
      <h4>${esc(i.name)}</h4>
      <p>${esc(i.area)} • ${priceTxt(i)}</p>
      <span class="st" style="margin:0">★ ${Number(i.rating || 4.2).toFixed(1)}</span>
    </div>
  </div>`;

async function load() {
  const q = $("#q") ? $("#q").value.trim() : "";
  const area = $("#areaFilter") ? $("#areaFilter").value : "";
  const maxPrice = $("#budgetFilter") ? $("#budgetFilter").value : "";

  let url;
  if (cat === "saved") {
    url = "/api/saved";
  } else {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (cat && cat !== "home" && cat !== "all") params.set("cat", cat);
    if (area) params.set("area", area);
    if (maxPrice) params.set("max_price", maxPrice);
    url = `/api/listings?${params.toString()}`;
  }

  let items = await api(url);
  if (cat === "saved" && q) {
    const ql = q.toLowerCase();
    items = items.filter(i => (i.name + i.area + i.info).toLowerCase().includes(ql));
  }
  loadedItems = items;

  if (cat === "home") {
    const pop = items.filter(x => x.cat === "pg" || x.cat === "mess").slice(0, 6);
    $("#list").innerHTML = (pop.length ? pop : items.slice(0, 6)).map(popCard).join("") || "<p>Nothing found.</p>";
  } else if ($("#list")) {
    $("#list").innerHTML = items.map(itemCard).join("") || `<div class="empty-box">No listings matched your filters. Try clearing filters or asking SettleIn Assistant!</div>`;
  }

  if (cat === "places" && typeof window.renderPlacesMarkers === "function") {
    window.renderPlacesMarkers(items);
  }
}

window.viewOnMap = function (id) {
  const item = loadedItems.find(x => x.id === id);
  if (item && typeof window.openMapModal === "function") {
    window.openMapModal(item);
  }
};

window.toggleSave = async function (id, btn) {
  const res = await post("/api/save/" + id);
  if (cat === "saved") {
    load();
    showToast("Removed from Saved");
    return;
  }
  if (btn) {
    btn.classList.toggle("saved", res.saved);
    btn.innerHTML = res.saved ? "♥" : "♡";
  }
  showToast(res.saved ? "Saved to favorites!" : "Removed from favorites");
};

/* ---------- Enquiry Modal ---------- */
function ensureModals() {
  if ($("#siEnqModal")) return;
  document.body.insertAdjacentHTML(
    "beforeend",
    `
    <div id="siEnqModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3 id="enqPropName">Enquire</h3><small id="enqPropArea"></small></div>
          <button type="button" class="si-close" onclick="closeModal('siEnqModal')">✕</button>
        </div>
        <form id="siEnqForm" class="si-form">
          <input type="hidden" id="enqListingId">
          <label>Your Phone Number<input id="enqPhone" placeholder="e.g. 9876543210" required></label>
          <label>Expected Move-in Date<input id="enqDate" type="date"></label>
          <label>Message to Owner<textarea id="enqMsg" rows="3" placeholder="Ask about room availability, deposit, mess timings, or visit slot..." required></textarea></label>
          <button type="submit" class="si-btn">Send Enquiry →</button>
        </form>
      </div>
    </div>

    <div id="siRevModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3 id="revPropName">Details &amp; Reviews</h3><small id="revPropInfo"></small></div>
          <button type="button" class="si-close" onclick="closeModal('siRevModal')">✕</button>
        </div>
        <div id="revMetaBox" class="si-meta-box"></div>
        <div id="revList" class="si-rev-list"></div>
        <form id="siRevForm" class="si-form" style="margin-top:10px;border-top:1px solid #e2ecfb;padding-top:10px">
          <input type="hidden" id="revListingId">
          <div style="display:flex;gap:8px;align-items:center">
            <label style="flex:1;margin:0">Rating
              <select id="revStars"><option value="5">★★★★★ (5)</option><option value="4">★★★★☆ (4)</option><option value="3">★★★☆☆ (3)</option><option value="2">★★☆☆☆ (2)</option><option value="1">★☆☆☆☆ (1)</option></select>
            </label>
          </div>
          <label>Write a Review<textarea id="revComment" rows="2" placeholder="Share your experience..." required></textarea></label>
          <button type="submit" class="si-btn">Post Review</button>
        </form>
      </div>
    </div>

    <div id="siMyEnqModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3>My Enquiries &amp; Replies</h3><small>Track responses from PG &amp; Mess owners</small></div>
          <button type="button" class="si-close" onclick="closeModal('siMyEnqModal')">✕</button>
        </div>
        <div id="myEnqList" class="si-rev-list" style="max-height:380px"></div>
      </div>
    </div>
    `
  );

  $("#siEnqForm").onsubmit = async e => {
    e.preventDefault();
    const res = await fetch("/api/enquiries", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        listing_id: Number($("#enqListingId").value),
        phone: $("#enqPhone").value.trim(),
        move_in_date: $("#enqDate").value,
        message: $("#enqMsg").value.trim(),
      }),
    });
    const d = await res.json();
    if (!res.ok) return showToast(d.error || "Could not send enquiry", true);
    closeModal("siEnqModal");
    $("#enqMsg").value = "";
    showToast(d.message || "Enquiry sent!");
  };

  $("#siRevForm").onsubmit = async e => {
    e.preventDefault();
    const lid = Number($("#revListingId").value);
    const res = await fetch(`/api/listings/${lid}/reviews`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rating: Number($("#revStars").value),
        comment: $("#revComment").value.trim(),
      }),
    });
    const d = await res.json();
    if (!res.ok) return showToast(d.error || "Could not submit review", true);
    $("#revComment").value = "";
    showToast("Review submitted!");
    await openReviewsModal(lid);
    load();
  };

  ["siEnqModal", "siRevModal", "siMyEnqModal"].forEach(id => {
    $("#" + id).onclick = e => {
      if (e.target.id === id) closeModal(id);
    };
  });
}

window.closeModal = id => document.getElementById(id)?.classList.add("hidden");

window.openEnquiryModal = function (id) {
  ensureModals();
  const item = loadedItems.find(x => x.id === id);
  if (!item) return;
  $("#enqListingId").value = item.id;
  $("#enqPropName").textContent = `Enquire: ${item.name}`;
  $("#enqPropArea").textContent = `${item.area}, Pune • ${priceTxt(item)}`;
  if (currentUser && currentUser.phone && !$("#enqPhone").value) {
    $("#enqPhone").value = currentUser.phone;
  }
  $("#siEnqModal").classList.remove("hidden");
};

window.openReviewsModal = async function (id) {
  ensureModals();
  const data = await api(`/api/listings/${id}`);
  loadedItems = loadedItems.map(x => (x.id === id ? { ...x, ...data } : x));
  if (!loadedItems.some(x => x.id === id)) loadedItems.push(data);

  $("#revListingId").value = id;
  $("#revPropName").textContent = data.name;
  $("#revPropInfo").textContent = `${data.area}, Pune • ${priceTxt(data)} • ★ ${Number(data.rating || 4.2).toFixed(1)}`;
  $("#revMetaBox").innerHTML = `
    <p><b>Details:</b> ${esc(data.info)}</p>
    ${data.address ? `<p><b>Address:</b> ${esc(data.address)}</p>` : ""}
    ${data.contact_phone ? `<p><b>Contact:</b> ${esc(data.contact_phone)}</p>` : ""}
    <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap">
      <button type="button" class="act-btn map-btn" onclick="openMapModal({id:${data.id},name:'${esc(data.name)}',area:'${esc(data.area)}',info:'${esc(data.info)}',lat:${data.lat},lng:${data.lng},cat:'${data.cat}',price:${data.price || 0},unit:'${esc(data.unit)}'})">🗺️ OpenStreetMap</button>
      <button type="button" class="act-btn enq-btn" onclick="closeModal('siRevModal');openEnquiryModal(${data.id})">✉️ Send Enquiry</button>
    </div>
  `;
  const revs = data.reviews || [];
  $("#revList").innerHTML = revs.length
    ? revs
        .map(
          r => `<div class="si-rev-item">
            <div style="display:flex;justify-content:space-between"><b>${esc(r.user_name)}</b><span class="st">${"★".repeat(r.rating)}${"☆".repeat(5 - r.rating)}</span></div>
            <p>${esc(r.comment)}</p>
            <small>${esc(r.created_at || "")}</small>
          </div>`
        )
        .join("")
    : `<p style="color:#64748b;font-size:12px">No reviews yet. Be the first to review!</p>`;
  $("#siRevModal").classList.remove("hidden");
};

window.openMyEnquiries = async function () {
  ensureModals();
  const list = await api("/api/my-enquiries");
  $("#myEnqList").innerHTML = list.length
    ? list
        .map(
          e => `<div class="si-rev-item">
            <div style="display:flex;justify-content:space-between;align-items:center">
              <b>${esc(e.listing_name)} (${esc(e.listing_area)})</b>
              <span class="v-pill ${e.status === "Replied" ? "" : "muted"}">${esc(e.status)}</span>
            </div>
            <p><b>You:</b> ${esc(e.message)}</p>
            ${e.owner_reply ? `<p style="color:#15803d;margin-top:4px"><b>Owner Reply:</b> ${esc(e.owner_reply)}</p>` : `<small>Waiting for owner reply...</small>`}
          </div>`
        )
        .join("")
    : `<p style="color:#64748b;font-size:13px">You haven't sent any enquiries yet. Click "Enquire" on any PG or Mess!</p>`;
  $("#siMyEnqModal").classList.remove("hidden");
};

/* ---------- Travel & Metro/Bus Route Planner (travel.html) ---------- */
let travelMap = null;
let travelLayer = null;

async function initTravelPlanner() {
  const fromSel = $("#routeFrom");
  const toSel = $("#routeTo");
  if (!fromSel || !toSel) return;

  const net = await api("/api/transit/network");
  const opts = net.areas.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join("");
  fromSel.innerHTML = opts;
  toSel.innerHTML = opts;
  fromSel.value = "Kothrud";
  toSel.value = "Shivajinagar";

  // Draw network on OpenStreetMap
  const L = await window.ensureLeaflet();
  travelMap = L.map("travelMap").setView([18.525, 73.855], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(travelMap);
  travelLayer = L.layerGroup().addTo(travelMap);

  const drawBaseNetwork = () => {
    travelLayer.clearLayers();
    const lineColors = { "Purple Line": "#7c3aed", "Aqua Line": "#0284c7" };
    Object.entries(net.metro_lines).forEach(([lineName, stations]) => {
      const coords = stations.map(s => [s.lat, s.lng]);
      L.polyline(coords, { color: lineColors[lineName] || "#2563eb", weight: 4, opacity: 0.75 }).addTo(travelLayer);
      stations.forEach(s => {
        L.circleMarker([s.lat, s.lng], {
          radius: s.interchange ? 7 : 5,
          color: "#fff",
          weight: 2,
          fillColor: lineColors[lineName],
          fillOpacity: 1,
        })
          .addTo(travelLayer)
          .bindPopup(`<b>${s.name}</b><br>${lineName} (${s.area})`);
      });
    });
  };
  drawBaseNetwork();

  // Render Bus Reference Cards
  if ($("#busGuide")) {
    $("#busGuide").innerHTML = net.bus_routes
      .map(
        b => `<div class="bus-card">
          <div class="bus-head"><span class="bus-no">Bus ${esc(b.route_no)}</span><small>${esc(b.fare)} • ${esc(b.frequency)}</small></div>
          <h4>${esc(b.name)}</h4>
          <p>${esc(b.notes)}</p>
        </div>`
      )
      .join("");
  }

  async function findRoute() {
    const from = fromSel.value;
    const to = toSel.value;
    const mode = $("#routeMode") ? $("#routeMode").value : "all";
    const data = await api(`/api/transit/routes?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&mode=${encodeURIComponent(mode)}`);
    $("#routeResults").innerHTML = data.routes
      .map(
        (r, idx) => `<div class="route-card ${idx === 0 ? "best" : ""}" onclick="highlightRoute(${idx})">
          <div class="rc-top">
            <span class="rc-mode">${esc(r.mode)}</span>
            ${r.badge ? `<span class="rc-badge">${esc(r.badge)}</span>` : ""}
            <span class="rc-meta">⏱ ${r.duration_min} mins • 💳 ${esc(r.fare)}</span>
          </div>
          <h4>${esc(r.title)}</h4>
          <ol>${r.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
          <small>Frequency: ${esc(r.frequency)}</small>
        </div>`
      )
      .join("");

    window._activeRoutes = data.routes;
    if (data.routes.length) highlightRoute(0);
  }

  window.highlightRoute = idx => {
    drawBaseNetwork();
    const r = (window._activeRoutes || [])[idx];
    if (!r || !r.coords || !r.coords.length) return;
    const poly = L.polyline(r.coords, { color: "#ef4444", weight: 6, dashArray: "8, 6" }).addTo(travelLayer);
    L.marker(r.coords[0]).addTo(travelLayer).bindPopup(`<b>Start:</b> ${fromSel.value}`).openPopup();
    if (r.coords.length > 1) {
      L.marker(r.coords[r.coords.length - 1]).addTo(travelLayer).bindPopup(`<b>Destination:</b> ${toSel.value}`);
    }
    travelMap.fitBounds(poly.getBounds(), { padding: [35, 35], maxZoom: 14 });
  };

  $("#routeForm").onsubmit = e => {
    e.preventDefault();
    findRoute();
  };
  findRoute();
}

/* ---------- Chip & Filter Bindings ---------- */
$$(".chips span").forEach(c => {
  c.onclick = () => {
    $$(".chips span").forEach(x => x.classList.remove("on"));
    c.classList.add("on");
    if ($("#q")) $("#q").value = c.dataset.q || "";
    load();
  };
});

(async () => {
  try {
    currentUser = await api("/api/me");
  } catch {
    return;
  }

  if ($("#hi")) {
    const badge = currentUser.verification_status === "verified" ? " ✓" : "";
    $("#hi").innerHTML = `Hi, ${esc(currentUser.name.split(" ")[0])}<small style="display:block;font-size:10px;color:#16a34a">${currentUser.role === "owner" ? "Owner" : "Verified Bachelor"}${badge}</small>`;
  }
  if ($("#av")) $("#av").textContent = (currentUser.name || "U")[0].toUpperCase();

  // Inject "My Enquiries" & optional "Owner Dashboard" shortcut in topbar user area
  const userBox = $(".top .user");
  if (userBox && !$("#myEnqNavBtn")) {
    const extra = currentUser.role === "owner"
      ? `<a href="owner.html" class="top-pill">Owner Panel</a>`
      : `<button type="button" id="myEnqNavBtn" class="top-pill" onclick="openMyEnquiries()">My Enquiries</button>`;
    userBox.insertAdjacentHTML("afterbegin", extra);
  }

  if ($("#logout")) {
    $("#logout").onclick = async e => {
      e.preventDefault();
      await post("/api/logout");
      location.href = "login.html";
    };
  }

  // Populate area filter if present
  if ($("#areaFilter")) {
    const net = await api("/api/transit/network");
    $("#areaFilter").innerHTML = `<option value="">All Pune Areas</option>` + net.areas.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join("");
    $("#areaFilter").onchange = load;
  }
  if ($("#budgetFilter")) $("#budgetFilter").onchange = load;

  const p = new URLSearchParams(location.search).get("q");
  if (p && $("#q")) $("#q").value = p;
  if ($("#q")) $("#q").oninput = load;

  await load();
  if (cat === "travel") {
    initTravelPlanner();
  }
})();
