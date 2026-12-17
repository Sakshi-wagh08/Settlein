/* SettleIn Owner & Provider Dashboard Logic */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

let dashData = null;
let areaCoords = {};
let pickerMap = null;
let pickerMarker = null;

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, isErr = false) {
  let t = $("#oToast");
  if (!t) {
    document.body.insertAdjacentHTML("beforeend", `<div id="oToast" class="o-toast"></div>`);
    t = $("#oToast");
  }
  t.textContent = msg;
  t.className = "o-toast show" + (isErr ? " err" : "");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.className = "o-toast"), 3200);
}

async function api(url, opts) {
  const res = await fetch(url, opts);
  if (res.status === 401 || res.status === 403) {
    location.href = "login.html";
    throw new Error("Auth required");
  }
  return res.json();
}

function renderStars(rating) {
  const n = Math.max(0, Math.min(5, Math.round(Number(rating) || 0)));
  let html = "";
  for (let i = 1; i <= 5; i++) {
    html += window.icon("star", { size: 12, cls: i <= n ? "star-active" : "star-muted" });
  }
  return html;
}

window.switchView = function (viewName) {
  $$(".section-view").forEach(v => v.classList.toggle("active", v.id === "view-" + viewName));
  $$("#ownerMenu a[data-view]").forEach(a => a.classList.toggle("active", a.dataset.view === viewName));
  window.scrollTo({ top: 0, behavior: "smooth" });
};

window.closeOwnerModal = id => document.getElementById(id)?.classList.add("hidden");

/* ---------- Render Dashboard ---------- */
function renderPropCard(p, thumbIdx) {
  const thumbCls = ["t1", "t2", "t3"][thumbIdx % 3];
  const st = (p.status || "active").toLowerCase();
  const stCls = st === "active" ? "active" : "pending";
  const stLabel = st.toUpperCase();
  const thumbStyle = p.image_url ? `style="background-image:url('${esc(p.image_url)}')"` : "";
  return `
    <article class="prop">
      <div class="thumb ${p.image_url ? "" : thumbCls}" ${thumbStyle}>
        <span class="tag ${stCls}">${stLabel}</span>
        <button type="button" class="heart" title="View on OpenStreetMap" aria-label="View on OpenStreetMap" onclick='openMapModal(${JSON.stringify({ id: p.id, name: p.name, area: p.area, info: p.info, lat: p.lat, lng: p.lng, cat: p.cat, price: p.price, unit: p.unit }).replace(/'/g, "&#39;")})'>
          ${window.icon("map-pin", { size: 13 })}
        </button>
      </div>
      <h4>${esc(p.name)}</h4>
      <p class="loc">${window.icon("map-pin", { size: 12 })} <span>${esc(p.area)}, Pune • Rs ${Number(p.price || 0).toLocaleString()}/${esc(p.unit || "mo")}</span></p>
      <p class="rate">${window.icon("star", { size: 12, cls: "star-active" })} ${Number(p.rating || 4.5).toFixed(1)} <small>(${p.rev_count || 0} reviews)</small></p>
      <p class="meta">
        <span>${window.icon("eye", { size: 12 })} ${p.views || 0}</span>
        <span>${window.icon("heart", { size: 12 })} ${p.fav_count || 0}</span>
        <span>${window.icon("mail", { size: 12 })} ${p.enq_count || 0}</span>
      </p>
      <div class="prop-actions">
        <button type="button" class="btn-view" onclick="editProperty(${p.id})">${window.icon("pencil", { size: 12 })} Edit</button>
        <button type="button" class="btn-dots" title="Toggle Active / Full" aria-label="Toggle availability" onclick="togglePropStatus(${p.id}, '${st}')">${window.icon("arrow-left-right", { size: 13 })}</button>
        <button type="button" class="btn-dots" title="Delete" aria-label="Delete listing" style="color:#dc2626" onclick="deleteProperty(${p.id})">${window.icon("trash-2", { size: 13 })}</button>
      </div>
    </article>`;
}

function renderAll(filterText = "") {
  if (!dashData) return;
  const { owner, stats, properties, enquiries, reviews, notifications } = dashData;
  const q = filterText.trim().toLowerCase();

  $("#ownerAv").textContent = (owner.name || "O")[0].toUpperCase();
  $("#ownerNameTop").textContent = owner.name;
  const docStatus = owner.document_status || "not_submitted";
  $("#ownerVerifyBadge").textContent =
    docStatus === "approved"
      ? "Verified Provider"
      : docStatus === "pending_review"
      ? "Verification Pending"
      : docStatus === "rejected"
      ? "Verification Rejected"
      : "Documents Not Submitted";

  $("#ownerWelcome").textContent = `Welcome back, ${owner.name.split(" ")[0]}!`;
  if (owner.shop_name) {
    $("#ownerHeroSub").innerHTML = `Managing <b>${esc(owner.shop_name)}</b> (${esc(owner.address || "Pune")}).<br>Update your PG/Mess details and reply to verified user enquiries.`;
  }

  $("#stProps").innerHTML = `${stats.total_properties} <em>Live</em>`;
  $("#stViews").innerHTML = `${Number(stats.total_views).toLocaleString()} <em>Total</em>`;
  $("#stFavs").innerHTML = `${stats.total_favorites} <em>Saved</em>`;
  $("#stEnqs").innerHTML = `${enquiries.length} <em>${stats.pending_enquiries} pending</em>`;
  $("#navEnqBadge").textContent = stats.pending_enquiries;
  $("#navNoteBadge").textContent = stats.unread_notifications;
  $("#topNoteCount").textContent = stats.unread_notifications;
  $("#perfTip").textContent = `${stats.total_views} Views`;
  $("#yMax").textContent = Math.max(100, stats.total_views + 50);
  $("#yMid").textContent = Math.max(50, Math.round((stats.total_views + 50) / 2));

  const filteredProps = q
    ? properties.filter(p => (p.name + p.area + p.cat + p.info).toLowerCase().includes(q))
    : properties;

  const addTile = `<div class="add-prop" onclick="openPropertyModal()">
    <div class="plus">${window.icon("plus", { size: 20 })}</div>
    <strong>Add New Property</strong>
    <small>List your next hostel, PG or mess</small>
  </div>`;

  $("#dashProps").innerHTML =
    (filteredProps.slice(0, 3).map((p, idx) => renderPropCard(p, idx)).join("") || "") + addTile;
  $("#allPropsGrid").innerHTML =
    (filteredProps.map((p, idx) => renderPropCard(p, idx)).join("") || "") + addTile;

  const filteredEnqs = q
    ? enquiries.filter(e => (e.bachelor_name + e.property_name + e.message).toLowerCase().includes(q))
    : enquiries;

  $("#dashEnqs").innerHTML = filteredEnqs.length
    ? filteredEnqs
        .slice(0, 4)
        .map(
          (e, idx) => `<li>
            <span class="av a${(idx % 5) + 1}">${esc((e.bachelor_name || "U")[0].toUpperCase())}</span>
            <div>
              <strong>${esc(e.bachelor_name)}</strong>
              <small>${esc(e.property_name)} • ${esc(e.status)}</small>
            </div>
            <button type="button" class="btn-view sm" onclick="openEnquiryReply(${e.id})">${e.status === "Replied" ? "View" : "Reply"}</button>
          </li>`
        )
        .join("")
    : `<li style="color:#64748b;font-size:12px">No enquiries from verified users yet.</li>`;

  $("#allEnqTable").innerHTML = filteredEnqs.length
    ? filteredEnqs
        .map(
          e => `<tr>
            <td><b>${esc(e.bachelor_name)}</b> <span class="badge-ok">Verified</span><br><small>${esc(e.bachelor_email)}${e.bachelor_phone ? " • " + esc(e.bachelor_phone) : ""}</small></td>
            <td><b>${esc(e.property_name)}</b><br><small>${esc(e.property_area)}</small></td>
            <td>${esc(e.message)}${e.owner_reply ? `<br><small style="color:#15803d"><b>Your Reply:</b> ${esc(e.owner_reply)}</small>` : ""}</td>
            <td>${esc(e.move_in_date || "Flexible")}</td>
            <td><span class="${e.status === "Replied" ? "badge-ok" : "badge-pending"}">${esc(e.status)}</span></td>
            <td><button type="button" class="btn-view sm" onclick="openEnquiryReply(${e.id})">${e.status === "Replied" ? "Edit Reply" : "Reply"}</button></td>
          </tr>`
        )
        .join("")
    : `<tr><td colspan="6" style="text-align:center;color:#64748b">No enquiries received yet.</td></tr>`;

  $("#dashAvgRating").textContent = `${stats.avg_rating || 4.5}/5`;
  $("#dashStars").innerHTML = renderStars(stats.avg_rating || 4.5);
  $("#dashRevCount").textContent = `Based on ${stats.total_reviews} review(s)`;

  const totalRevs = Math.max(1, stats.total_reviews);
  $("#dashStarBars").innerHTML = [5, 4, 3, 2, 1]
    .map(s => {
      const cnt = stats.star_dist?.[String(s)] || 0;
      const pct = Math.round((cnt / totalRevs) * 100);
      return `<div><span>${s}</span><i><b style="width:${pct}%"></b></i><em>${pct}%</em></div>`;
    })
    .join("");

  $("#dashQuotes").innerHTML = reviews.length
    ? reviews
        .slice(0, 2)
        .map(
          (r, i) => `<div class="q">
            <span class="av a${i + 4}">${esc((r.user_name || "U")[0].toUpperCase())}</span>
            <div>
              <strong>${esc(r.user_name)}</strong>
              <div class="stars sm">${renderStars(r.rating)}</div>
              <p>"${esc(r.comment)}"</p>
              <small>${esc(r.property_name)}</small>
            </div>
          </div>`
        )
        .join("")
    : `<p style="color:#64748b;font-size:12px">No reviews yet.</p>`;

  $("#allReviewsList").innerHTML = reviews.length
    ? reviews
        .map(
          r => `<div class="doc-row">
            <div>
              <strong>${esc(r.user_name)}</strong> on <b>${esc(r.property_name)}</b>
              <div class="stars sm">${renderStars(r.rating)}</div>
              <p style="margin-top:4px">${esc(r.comment)}</p>
            </div>
            <small>${esc(r.created_at || "")}</small>
          </div>`
        )
        .join("")
    : `<p style="color:#64748b">No reviews submitted on your listings yet.</p>`;

  const noteHtml = n => `<li>
    <span class="dot ${n.is_read ? "green" : "blue"}">${n.is_read ? window.icon("check", { size: 11 }) : ""}</span>
    <p>${esc(n.message)}</p>
    <em>${esc((n.created_at || "").slice(0, 10))}</em>
  </li>`;
  $("#dashNotes").innerHTML = notifications.slice(0, 4).map(noteHtml).join("") || `<li><p>All caught up!</p></li>`;
  $("#allNotesList").innerHTML = notifications.map(noteHtml).join("") || `<li><p>No notifications.</p></li>`;

  const sel = $("#propAnalyticsSelect");
  if (properties.length) {
    sel.innerHTML = properties.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    const updateMini = () => {
      const p = properties.find(x => String(x.id) === sel.value) || properties[0];
      $("#anViews").textContent = p.views || 0;
      $("#anFavs").textContent = p.fav_count || 0;
      $("#anRevs").textContent = p.rev_count || 0;
      $("#anEnqs").textContent = p.enq_count || 0;
    };
    sel.onchange = updateMini;
    updateMini();
  } else {
    sel.innerHTML = `<option>No properties yet</option>`;
  }

  // Owner Documents & Verification Status
  const pill = $("#ownerDocPill");
  if (docStatus === "approved") {
    pill.className = "badge-ok";
    pill.textContent = "Approved";
  } else if (docStatus === "pending_review") {
    pill.className = "badge-pending";
    pill.textContent = "Pending Review";
  } else if (docStatus === "rejected") {
    pill.className = "badge-err";
    pill.textContent = "Rejected";
  } else {
    pill.className = "badge-muted";
    pill.textContent = "Not Submitted";
  }

  if (docStatus === "rejected" && owner.rejection_reason) {
    $("#ownerRejectBanner").classList.remove("hidden");
    $("#ownerRejectReason").textContent = owner.rejection_reason;
  } else {
    $("#ownerRejectBanner").classList.add("hidden");
  }

  const canUploadDoc = docStatus === "not_submitted" || docStatus === "rejected";
  $("#extraDocForm").classList.toggle("hidden", !canUploadDoc);
  $("#ownerDocLockedMsg").classList.toggle("hidden", canUploadDoc);
  if (!canUploadDoc) {
    $("#ownerDocLockedMsg").textContent =
      docStatus === "pending_review"
        ? "Your verification submission is currently pending administrator review."
        : "Your owner verification has been approved.";
  }

  const docs = owner.documents || [];
  $("#docsList").innerHTML = docs.length
    ? docs
        .map(d => {
          const st = d.status || "pending_review";
          const bCls = st === "approved" || st === "verified" ? "badge-ok" : st === "rejected" ? "badge-err" : "badge-pending";
          const label = st === "approved" || st === "verified" ? "Approved" : st === "rejected" ? "Rejected" : "Pending Review";
          return `<div class="doc-row">
            <div>
              <strong>${esc(d.doc_label)}</strong> <span class="${bCls}">${label}</span>
              <p style="font-size:12px;color:#475569;margin-top:3px">${esc(d.original_filename)} • ${esc(d.verification_note || "")}</p>
            </div>
            <a class="btn btn-outline btn-xs" target="_blank" rel="noopener" href="/api/documents/${d.id}/file">${window.icon("external-link", { size: 13 })} View Document</a>
          </div>`;
        })
        .join("")
    : `<p style="color:#64748b">No verification documents submitted yet.</p>`;

  $("#profName").value = owner.name || "";
  $("#profEmail").value = owner.email || "";
  $("#profPhone").value = owner.phone || "";
  $("#profShop").value = owner.shop_name || "";
  $("#profAddr").value = owner.address || "";
}

async function refreshDashboard() {
  dashData = await api("/api/owner/dashboard");
  renderAll($("#ownerSearch").value);
}

/* ---------- OpenStreetMap Picker ---------- */
async function initPickerMap(lat, lng) {
  const L = await window.ensureLeaflet();
  if (pickerMap) {
    pickerMap.remove();
    pickerMap = null;
  }
  setTimeout(() => {
    pickerMap = L.map("ownerPickerMap").setView([lat, lng], 14);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap",
    }).addTo(pickerMap);
    pickerMarker = L.marker([lat, lng], { draggable: true }).addTo(pickerMap);

    const setPos = (lt, ln) => {
      $("#pmLat").value = lt.toFixed(6);
      $("#pmLng").value = ln.toFixed(6);
      $("#pmCoordsText").textContent = `${lt.toFixed(4)}, ${ln.toFixed(4)}`;
    };

    pickerMarker.on("dragend", e => {
      const p = e.target.getLatLng();
      setPos(p.lat, p.lng);
    });
    pickerMap.on("click", e => {
      pickerMarker.setLatLng(e.latlng);
      setPos(e.latlng.lat, e.latlng.lng);
    });
  }, 80);
}

window.openPropertyModal = async function (defaultCat = "pg", editProp = null) {
  $("#pmId").value = editProp ? editProp.id : "";
  $("#propModalTitle").textContent = editProp ? `Edit: ${editProp.name}` : "Add New PG / Mess / Service";
  $("#pmCat").value = editProp ? editProp.cat : defaultCat;
  $("#pmArea").value = editProp ? editProp.area : "Kothrud";
  $("#pmName").value = editProp ? editProp.name : "";
  $("#pmPrice").value = editProp ? editProp.price : (defaultCat === "mess" ? 2800 : 6500);
  $("#pmUnit").value = editProp ? (editProp.unit || "month") : "month";
  $("#pmStatus").value = editProp ? (editProp.status || "active") : "active";
  $("#pmSharing").value = editProp ? (editProp.sharing_type || "") : "";
  $("#pmPhone").value = editProp ? (editProp.phone || "") : (dashData?.owner?.phone || "");
  $("#pmTimings").value = editProp ? (editProp.timings || "") : "";
  $("#pmImage").value = "";
  $("#pmAddr").value = editProp ? (editProp.address || "") : "";
  $("#pmAmenities").value = editProp ? (editProp.amenities || "") : "";
  $("#pmInfo").value = editProp ? (editProp.info || "") : "";

  const areaDef = areaCoords[$("#pmArea").value] || [18.5204, 73.8567];
  const lat = editProp && editProp.lat ? Number(editProp.lat) : areaDef[0];
  const lng = editProp && editProp.lng ? Number(editProp.lng) : areaDef[1];
  $("#pmLat").value = lat;
  $("#pmLng").value = lng;
  $("#pmCoordsText").textContent = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;

  $("#propModal").classList.remove("hidden");
  initPickerMap(lat, lng);
};

window.editProperty = function (id) {
  const prop = dashData?.properties?.find(p => p.id === id);
  if (prop) openPropertyModal(prop.cat, prop);
};

window.togglePropStatus = async function (id, cur) {
  const next = cur === "active" ? "full" : "active";
  await api(`/api/owner/properties/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status: next }),
  });
  toast(`Property marked as ${next.toUpperCase()}`);
  refreshDashboard();
};

window.deleteProperty = async function (id) {
  if (!confirm("Delete this property listing?")) return;
  await api(`/api/owner/properties/${id}`, { method: "DELETE" });
  toast("Property deleted");
  refreshDashboard();
};

window.openEnquiryReply = function (enqId) {
  const enq = dashData?.enquiries?.find(e => e.id === enqId);
  if (!enq) return;
  $("#erId").value = enq.id;
  $("#erReply").value = enq.owner_reply || "";
  $("#erStudentBox").innerHTML = `
    <p><b>Verified User:</b> ${esc(enq.bachelor_name)} (${esc(enq.bachelor_email)})</p>
    ${enq.bachelor_phone ? `<p><b>Phone:</b> ${esc(enq.bachelor_phone)}</p>` : ""}
    <p><b>Property:</b> ${esc(enq.property_name)} • <b>Move-in:</b> ${esc(enq.move_in_date || "Flexible")}</p>
    <p style="margin-top:6px"><b>Message:</b> "${esc(enq.message)}"</p>
  `;
  $("#enqReplyModal").classList.remove("hidden");
};

/* ---------- Event Listeners ---------- */
document.addEventListener("DOMContentLoaded", async () => {
  const net = await api("/api/transit/network");
  areaCoords = net.area_coords || {};
  $("#pmArea").innerHTML = net.areas.map(a => `<option value="${esc(a)}">${esc(a)}</option>`).join("");

  $("#pmArea").onchange = () => {
    const c = areaCoords[$("#pmArea").value];
    if (c && pickerMap && pickerMarker) {
      pickerMap.setView(c, 14);
      pickerMarker.setLatLng(c);
      $("#pmLat").value = c[0];
      $("#pmLng").value = c[1];
      $("#pmCoordsText").textContent = `${c[0].toFixed(4)}, ${c[1].toFixed(4)}`;
    }
  };

  $$("#ownerMenu a").forEach(a => {
    if (a.dataset.view) {
      a.onclick = e => {
        e.preventDefault();
        switchView(a.dataset.view);
      };
    } else if (a.dataset.action === "openAdd") {
      a.onclick = e => {
        e.preventDefault();
        openPropertyModal("pg");
      };
    }
  });

  $("#ownerSearch").oninput = e => renderAll(e.target.value);

  $("#propForm").onsubmit = async e => {
    e.preventDefault();
    const id = $("#pmId").value;
    const fd = new FormData();
    fd.append("cat", $("#pmCat").value);
    fd.append("area", $("#pmArea").value);
    fd.append("name", $("#pmName").value.trim());
    fd.append("price", $("#pmPrice").value || "0");
    fd.append("unit", $("#pmUnit").value);
    fd.append("status", $("#pmStatus").value);
    fd.append("sharing_type", $("#pmSharing").value.trim());
    fd.append("phone", $("#pmPhone").value.trim());
    fd.append("timings", $("#pmTimings").value.trim());
    fd.append("address", $("#pmAddr").value.trim());
    fd.append("amenities", $("#pmAmenities").value.trim());
    fd.append("info", $("#pmInfo").value.trim());
    fd.append("lat", $("#pmLat").value);
    fd.append("lng", $("#pmLng").value);
    if ($("#pmImage").files[0]) {
      fd.append("image", $("#pmImage").files[0]);
    }

    const url = id ? `/api/owner/properties/${id}` : "/api/owner/properties";
    const method = id ? "PUT" : "POST";
    const res = await fetch(url, { method, body: fd });
    const data = await res.json();
    if (!res.ok) return toast(data.error || "Could not save listing", true);
    closeOwnerModal("propModal");
    toast(id ? "Listing updated!" : "New listing published!");
    refreshDashboard();
  };

  $("#erForm").onsubmit = async e => {
    e.preventDefault();
    const enqId = $("#erId").value;
    const res = await api(`/api/owner/enquiries/${enqId}/reply`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reply: $("#erReply").value.trim(), status: "Replied" }),
    });
    if (res.error) return toast(res.error, true);
    closeOwnerModal("enqReplyModal");
    toast("Reply sent to user!");
    refreshDashboard();
  };

  $("#markReadBtn").onclick = async () => {
    await api("/api/owner/notifications/read", { method: "POST" });
    toast("Notifications marked as read");
    refreshDashboard();
  };

  $("#extraDocForm").onsubmit = async e => {
    e.preventDefault();
    const f = $("#extraDocFile").files[0];
    if (!f) return;
    const sel = $("#ownerDocType");
    const fd = new FormData();
    fd.append("doc_type", sel.value);
    fd.append("doc_label", sel.options[sel.selectedIndex]?.text || sel.value);
    fd.append("file", f);
    const res = await fetch("/api/profile/documents", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) return toast(data.error || "Document upload failed", true);
    $("#extraDocForm").reset();
    toast("Document submitted for admin review!");
    refreshDashboard();
  };

  $("#ownerProfileForm").onsubmit = async e => {
    e.preventDefault();
    await api("/api/owner/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: $("#profName").value.trim(),
        phone: $("#profPhone").value.trim(),
        shop_name: $("#profShop").value.trim(),
        address: $("#profAddr").value.trim(),
      }),
    });
    toast("Profile updated!");
    refreshDashboard();
  };

  $("#ownerLogout").onclick = async e => {
    e.preventDefault();
    await api("/api/logout", { method: "POST" });
    location.href = "login.html";
  };

  ["propModal", "enqReplyModal"].forEach(id => {
    $("#" + id).onclick = e => {
      if (e.target.id === id) closeOwnerModal(id);
    };
  });

  await refreshDashboard();
});
