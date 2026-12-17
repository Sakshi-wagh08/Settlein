/* SettleIn User Portal App Logic */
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
const cardImg = i => (i.image_url ? i.image_url : imgFor(i.cat));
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
  showToast.t = setTimeout(() => (t.className = "si-toast"), 3400);
}
window.showToast = showToast;

function renderStars(rating) {
  const n = Math.max(0, Math.min(5, Math.round(Number(rating) || 0)));
  let html = "";
  for (let i = 1; i <= 5; i++) {
    html += window.icon("star", { size: 13, cls: i <= n ? "star-active" : "star-muted" });
  }
  return html;
}

const itemCard = i => {
  const canEnq = Boolean(currentUser?.can_enquire);
  const enqLabel = canEnq ? "Enquire" : "Enquire (Verify First)";
  return `
  <div class="item" data-id="${i.id}">
    <img src="${esc(cardImg(i))}" alt="${esc(i.name)}">
    <div class="ib">
      <div class="ib-head">
        <h3>${esc(i.name)}</h3>
        ${
          i.owner_id
            ? `<span class="v-pill">${window.icon("shield-check", { size: 12 })} ${i.owner_verified ? "Verified Owner" : "Listed Owner"}</span>`
            : `<span class="v-pill muted">${window.icon("compass", { size: 12 })} Pune Guide</span>`
        }
        ${i.status === "full" ? `<span class="status-pill pill-warn">Currently Full</span>` : ""}
      </div>
      <p>${esc(i.info)}</p>
      <p class="loc-line">${window.icon("map-pin", { size: 13 })} <span>${esc(i.area)}, Pune${i.address ? " • " + esc(i.address) : ""}</span></p>
      ${i.timings ? `<p class="loc-line">${window.icon("clock", { size: 13 })} <span>${esc(i.timings)}</span></p>` : ""}
      <div class="ib-meta">
        <b>${priceTxt(i)}</b>
        <span class="st">${window.icon("star", { size: 13, cls: "star-active" })} ${Number(i.rating || 4.2).toFixed(1)} (${i.review_count || 0})</span>
      </div>
      <div class="ib-actions">
        <button type="button" class="act-btn map-btn" onclick="viewOnMap(${i.id})">${window.icon("map", { size: 14 })} View on OpenMap</button>
        <button type="button" class="act-btn enq-btn ${canEnq ? "" : "locked"}" onclick="openEnquiryModal(${i.id})">${window.icon(canEnq ? "mail" : "lock", { size: 14 })} ${enqLabel}</button>
        <button type="button" class="act-btn rev-btn" onclick="openReviewsModal(${i.id})">${window.icon("star", { size: 14 })} Details &amp; Reviews</button>
      </div>
    </div>
    <button type="button" class="hrt ${i.is_saved ? "saved" : ""}" title="Save listing" aria-label="Save listing" onclick="toggleSave(${i.id}, this)">
      ${window.icon("heart", { size: 20 })}
    </button>
  </div>`;
};

const popCard = i => `
  <div class="pc" onclick="openReviewsModal(${i.id})" style="cursor:pointer">
    <img src="${esc(cardImg(i))}" alt="${esc(i.name)}">
    <div>
      <h4>${esc(i.name)}</h4>
      <p>${esc(i.area)} • ${priceTxt(i)}</p>
      <span class="st" style="margin:0">${window.icon("star", { size: 12, cls: "star-active" })} ${Number(i.rating || 4.2).toFixed(1)}</span>
    </div>
  </div>`;

async function load() {
  if (cat === "profile") return;
  const q = $("#q") ? $("#q").value.trim() : "";
  const area = $("#areaFilter") ? $("#areaFilter").value : "";
  const maxPrice = $("#budgetFilter") ? $("#budgetFilter").value : "";
  const sort = $("#sortFilter") ? $("#sortFilter").value : "rating";

  let url;
  if (cat === "saved") {
    url = "/api/saved";
  } else {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (cat && cat !== "home" && cat !== "all") params.set("cat", cat);
    if (area) params.set("area", area);
    if (maxPrice) params.set("max_price", maxPrice);
    if (sort) params.set("sort", sort);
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
    $("#list").innerHTML =
      items.map(itemCard).join("") ||
      `<div class="empty-box">No listings matched your filters. Try clearing filters or asking SettleIn Assistant.</div>`;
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
  }
  showToast(res.saved ? "Saved to favorites" : "Removed from favorites");
};

/* ---------- Modals (Enquiry, Verification Gate, Reviews & Report, My Enquiries) ---------- */
function ensureModals() {
  if ($("#siEnqModal")) return;
  document.body.insertAdjacentHTML(
    "beforeend",
    `
    <div id="siGateModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div>
            <h3>Verification Required to Enquire</h3>
            <small>Protect owners &amp; tenants with verified accounts</small>
          </div>
          <button type="button" class="si-close" aria-label="Close" onclick="closeModal('siGateModal')">${window.icon("x", { size: 16 })}</button>
        </div>
        <div class="gate-box">
          Complete your email and document verification to directly enquire with PG and mess owners. You can continue browsing listings and exploring routes in the meantime.
        </div>
        <div id="gateSteps" class="gate-steps"></div>
        <div style="display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap">
          <button type="button" class="si-btn outline" onclick="closeModal('siGateModal')">Continue Browsing</button>
          <a href="profile.html#verification" class="si-btn">${window.icon("shield-check", { size: 15 })} Go to Profile &amp; Verify</a>
        </div>
      </div>
    </div>

    <div id="siEnqModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3 id="enqPropName">Enquire</h3><small id="enqPropArea"></small></div>
          <button type="button" class="si-close" aria-label="Close" onclick="closeModal('siEnqModal')">${window.icon("x", { size: 16 })}</button>
        </div>
        <form id="siEnqForm" class="si-form">
          <input type="hidden" id="enqListingId">
          <label>Your Phone Number<input id="enqPhone" placeholder="e.g. 9876543210" required></label>
          <label>Expected Move-in Date<input id="enqDate" type="date"></label>
          <label>Message to Owner<textarea id="enqMsg" rows="3" placeholder="Ask about room availability, deposit, mess timings, or visit slot..." required></textarea></label>
          <button type="submit" class="si-btn">${window.icon("send", { size: 15 })} Send Enquiry</button>
        </form>
      </div>
    </div>

    <div id="siRevModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3 id="revPropName">Details &amp; Reviews</h3><small id="revPropInfo"></small></div>
          <button type="button" class="si-close" aria-label="Close" onclick="closeModal('siRevModal')">${window.icon("x", { size: 16 })}</button>
        </div>
        <div id="revMetaBox" class="si-meta-box"></div>
        <div id="reportBox" class="hidden" style="background:#fef2f2;border:1px solid #fecaca;border-radius:12px;padding:12px;margin-bottom:10px">
          <form id="siReportForm" class="si-form">
            <input type="hidden" id="repListingId">
            <label>Report Reason
              <select id="repReason" required>
                <option value="Inaccurate pricing or details">Inaccurate pricing or details</option>
                <option value="Listing unavailable or fake">Listing unavailable or fake</option>
                <option value="Suspicious or abusive contact">Suspicious or abusive contact</option>
                <option value="Other policy violation">Other policy violation</option>
              </select>
            </label>
            <label>Additional Details<textarea id="repDetails" rows="2" placeholder="Provide brief context for our moderation team..."></textarea></label>
            <div style="display:flex;gap:8px;justify-content:flex-end">
              <button type="button" class="si-btn outline" onclick="document.getElementById('reportBox').classList.add('hidden')">Cancel</button>
              <button type="submit" class="si-btn" style="background:#dc2626">Submit Report</button>
            </div>
          </form>
        </div>
        <div id="revList" class="si-rev-list"></div>
        <form id="siRevForm" class="si-form" style="margin-top:10px;border-top:1px solid #e2ecfb;padding-top:10px">
          <input type="hidden" id="revListingId">
          <label>Rating
            <select id="revStars">
              <option value="5">5 - Excellent</option>
              <option value="4">4 - Good</option>
              <option value="3">3 - Average</option>
              <option value="2">2 - Fair</option>
              <option value="1">1 - Poor</option>
            </select>
          </label>
          <label>Write a Review<textarea id="revComment" rows="2" placeholder="Share your experience..." required></textarea></label>
          <button type="submit" class="si-btn">${window.icon("star", { size: 15 })} Post Review</button>
        </form>
      </div>
    </div>

    <div id="siMyEnqModal" class="si-modal hidden">
      <div class="si-modal-box">
        <div class="si-modal-head">
          <div><h3>My Enquiries &amp; Replies</h3><small>Track responses from PG &amp; Mess owners</small></div>
          <button type="button" class="si-close" aria-label="Close" onclick="closeModal('siMyEnqModal')">${window.icon("x", { size: 16 })}</button>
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
    if (!res.ok) {
      if (d.code === "VERIFICATION_REQUIRED") {
        closeModal("siEnqModal");
        openVerificationGate(d.verification);
        return;
      }
      return showToast(d.error || "Could not send enquiry", true);
    }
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

  $("#siReportForm").onsubmit = async e => {
    e.preventDefault();
    const lid = Number($("#repListingId").value);
    const res = await fetch(`/api/listings/${lid}/report`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        reason: $("#repReason").value,
        details: $("#repDetails").value.trim(),
      }),
    });
    const d = await res.json();
    if (!res.ok) return showToast(d.error || "Could not submit report", true);
    $("#repDetails").value = "";
    $("#reportBox").classList.add("hidden");
    showToast(d.message || "Report submitted");
  };

  ["siGateModal", "siEnqModal", "siRevModal", "siMyEnqModal"].forEach(id => {
    $("#" + id).onclick = e => {
      if (e.target.id === id) closeModal(id);
    };
  });
}

function openVerificationGate(verif) {
  ensureModals();
  const v = verif || {
    email_verified: Boolean(currentUser?.email_verified),
    document_status: currentUser?.document_status || "not_submitted",
    rejection_reason: currentUser?.rejection_reason || "",
  };
  const docStatus = v.document_status || "not_submitted";
  const docSubmitted = docStatus === "pending_review" || docStatus === "approved";
  const docApproved = docStatus === "approved";

  const statusText = {
    not_submitted: "Not Submitted",
    pending_review: "Pending Admin Review",
    approved: "Approved",
    rejected: "Rejected",
  }[docStatus] || "Incomplete";

  const rows = [
    { label: "1. Email Verification", ok: Boolean(v.email_verified), state: v.email_verified ? "Verified" : "Incomplete" },
    { label: "2. Identity Document Submission", ok: docSubmitted, state: docSubmitted ? "Submitted" : docStatus === "rejected" ? "Resubmit Required" : "Not Submitted" },
    { label: "3. Administrator Document Approval", ok: docApproved, state: statusText },
  ];

  $("#gateSteps").innerHTML =
    rows
      .map(
        r => `<div class="gate-step ${r.ok ? "done" : ""}">
          <span style="display:inline-flex;align-items:center;gap:8px">${window.icon(r.ok ? "check-circle-2" : "clock", { size: 15 })} ${esc(r.label)}</span>
          <strong>${esc(r.state)}</strong>
        </div>`
      )
      .join("") +
    (docStatus === "rejected" && v.rejection_reason
      ? `<div class="rejection-box" style="margin:6px 0 0">${window.icon("alert-triangle", { size: 16 })}<div><strong>Rejection Reason:</strong><p>${esc(v.rejection_reason)}</p></div></div>`
      : "");

  $("#siGateModal").classList.remove("hidden");
}

window.closeModal = id => document.getElementById(id)?.classList.add("hidden");

window.openEnquiryModal = function (id) {
  ensureModals();
  if (!currentUser || !currentUser.can_enquire) {
    openVerificationGate();
    return;
  }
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
  $("#repListingId").value = id;
  $("#reportBox").classList.add("hidden");
  $("#revPropName").textContent = data.name;
  $("#revPropInfo").textContent = `${data.area}, Pune • ${priceTxt(data)} • Rating ${Number(data.rating || 4.2).toFixed(1)}/5`;

  const canEnq = Boolean(currentUser?.can_enquire);
  $("#revMetaBox").innerHTML = `
    <p><b>Details:</b> ${esc(data.info)}</p>
    ${data.address ? `<p><b>Address:</b> ${esc(data.address)}</p>` : ""}
    ${data.contact_phone ? `<p><b>Contact:</b> ${esc(data.contact_phone)}</p>` : ""}
    <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap">
      <button type="button" class="act-btn map-btn" id="revMapBtn">${window.icon("map", { size: 14 })} OpenStreetMap</button>
      <button type="button" class="act-btn enq-btn ${canEnq ? "" : "locked"}" onclick="closeModal('siRevModal');openEnquiryModal(${data.id})">${window.icon(canEnq ? "mail" : "lock", { size: 14 })} ${canEnq ? "Send Enquiry" : "Enquire (Verify First)"}</button>
      <button type="button" class="act-btn" style="color:#b91c1c;border-color:#fecaca;background:#fef2f2" onclick="document.getElementById('reportBox').classList.toggle('hidden')">${window.icon("flag", { size: 14 })} Report</button>
    </div>
  `;
  $("#revMapBtn").onclick = () => window.openMapModal(data);

  const revs = data.reviews || [];
  $("#revList").innerHTML = revs.length
    ? revs
        .map(
          r => `<div class="si-rev-item">
            <div style="display:flex;justify-content:space-between;align-items:center"><b>${esc(r.user_name)}</b><span class="st">${renderStars(r.rating)}</span></div>
            <p style="margin-top:4px">${esc(r.comment)}</p>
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
    : `<p style="color:#64748b;font-size:13px">You haven't sent any enquiries yet.</p>`;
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
            <span class="rc-meta">${window.icon("clock", { size: 13 })} ${r.duration_min} mins • ${esc(r.fare)}</span>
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

  const verStatusLabel = currentUser.can_enquire
    ? "Verified"
    : currentUser.document_status === "pending_review"
    ? "Pending Review"
    : currentUser.document_status === "rejected"
    ? "Docs Rejected"
    : "Unverified";

  if ($("#hi")) {
    const roleTxt = currentUser.role === "owner" ? "Owner" : currentUser.role === "admin" ? "Admin" : verStatusLabel;
    const color = currentUser.can_enquire ? "#15803d" : "#b45309";
    $("#hi").innerHTML = `Hi, ${esc(currentUser.name.split(" ")[0])}<small style="display:block;font-size:10px;color:${color}">${roleTxt}</small>`;
  }
  if ($("#av")) $("#av").textContent = (currentUser.name || "U")[0].toUpperCase();

  const userBox = $(".top .user");
  if (userBox && !$("#userNavExtras")) {
    let extra = "";
    if (currentUser.role === "owner") {
      extra += `<a href="owner.html" class="top-pill">${window.icon("layout-dashboard", { size: 13 })} Owner Panel</a>`;
    } else if (currentUser.role === "admin") {
      extra += `<a href="admin.html" class="top-pill">${window.icon("shield-check", { size: 13 })} Admin Panel</a>`;
    } else {
      extra += `<a href="profile.html#verification" class="top-pill ${currentUser.can_enquire ? "ok" : "warn"}">${window.icon(currentUser.can_enquire ? "shield-check" : "shield-alert", { size: 13 })} ${verStatusLabel}</a>`;
      extra += `<button type="button" id="myEnqNavBtn" class="top-pill" onclick="openMyEnquiries()">${window.icon("mail", { size: 13 })} My Enquiries</button>`;
    }
    userBox.insertAdjacentHTML("afterbegin", `<span id="userNavExtras" style="display:contents">${extra}</span>`);
  }

  // Show gentle verification reminder banner on discovery pages for unverified users
  if (currentUser.role === "user" && !currentUser.can_enquire && cat !== "profile" && !$(".verify-banner")) {
    const mainEl = $("main");
    const topEl = $(".top");
    if (mainEl && topEl) {
      const msg =
        currentUser.document_status === "pending_review"
          ? "Your identity documents are pending admin review. You can browse all listings and routes while awaiting approval for direct enquiries."
          : currentUser.document_status === "rejected"
          ? "Your document verification was rejected. Please resubmit your ID on your Profile page to unlock direct enquiries."
          : "Complete your identity document verification on your Profile page to directly enquire with PG and mess owners.";
      topEl.insertAdjacentHTML(
        "afterend",
        `<div class="verify-banner">
          <div class="verify-banner-left">
            ${window.icon("shield-alert", { size: 18 })}
            <div><strong>Verification Required for Direct Enquiries</strong><span>${esc(msg)}</span></div>
          </div>
          <a href="profile.html#verification" class="si-btn" style="padding:7px 14px;font-size:12px">${window.icon("user-check", { size: 14 })} Go to Profile</a>
        </div>`
      );
    }
  }

  if ($("#logout")) {
    $("#logout").onclick = async e => {
      e.preventDefault();
      await post("/api/logout");
      location.href = "login.html";
    };
  }

  if ($("#areaFilter")) {
    const net = await api("/api/transit/network");
    $("#areaFilter").innerHTML = `<option value="">All Pune Areas</option>` + net.areas.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join("");
    $("#areaFilter").onchange = load;
  }
  if ($("#budgetFilter")) $("#budgetFilter").onchange = load;
  if ($("#sortFilter")) $("#sortFilter").onchange = load;

  const p = new URLSearchParams(location.search).get("q");
  if (p && $("#q")) $("#q").value = p;
  if ($("#q")) $("#q").oninput = load;

  await load();
  if (cat === "travel") {
    initTravelPlanner();
  }
})();
