/* SettleIn Administrator Dashboard Logic */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, isErr = false) {
  let t = $("#aToast");
  if (!t) {
    document.body.insertAdjacentHTML("beforeend", `<div id="aToast" class="o-toast"></div>`);
    t = $("#aToast");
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
    throw new Error("Admin authorization required");
  }
  const data = await res.json();
  if (!res.ok) {
    toast(data.error || "Request failed", true);
    throw new Error(data.error || "Request failed");
  }
  return data;
}

window.closeAdminModal = id => document.getElementById(id)?.classList.add("hidden");

window.switchAdminView = function (viewName) {
  $$(".section-view").forEach(v => v.classList.toggle("active", v.id === "view-" + viewName));
  $$("#adminMenu a[data-view]").forEach(a => a.classList.toggle("active", a.dataset.view === viewName));
  if (viewName === "verifications") loadVerifications();
  if (viewName === "users") loadUsers();
  if (viewName === "listings") loadListings();
  if (viewName === "reports") loadReports();
};

function docBadge(status) {
  if (status === "approved") return `<span class="badge-ok">Approved</span>`;
  if (status === "pending_review") return `<span class="badge-pending">Pending Review</span>`;
  if (status === "rejected") return `<span class="badge-err">Rejected</span>`;
  return `<span class="badge-muted">Not Submitted</span>`;
}

async function loadOverview() {
  const d = await api("/api/admin/dashboard");
  $("#adminAv").textContent = (d.admin.name || "A")[0].toUpperCase();
  $("#adminNameTop").textContent = d.admin.name;

  $("#adStUsers").innerHTML = `${d.stats.total_users} <em>+ ${d.stats.total_owners} owners</em>`;
  $("#adStPending").textContent = d.stats.pending_verifications;
  $("#adStListings").innerHTML = `${d.stats.active_listings} <em>/ ${d.stats.total_listings}</em>`;
  $("#adStReports").textContent = d.stats.open_reports;
  $("#navVerifBadge").textContent = d.stats.pending_verifications;
  $("#navReportBadge").textContent = d.stats.open_reports;

  $("#adminNotesList").innerHTML = d.notifications.length
    ? d.notifications
        .map(
          n => `<li>
            <span class="dot ${n.is_read ? "green" : "blue"}"></span>
            <p>${esc(n.message)}</p>
            <em>${esc((n.created_at || "").slice(0, 10))}</em>
          </li>`
        )
        .join("")
    : `<li><p>No recent alerts.</p></li>`;

  const pending = await api("/api/admin/verifications?status=pending_review");
  $("#dashPendingVerifs").innerHTML = pending.length
    ? pending.slice(0, 4).map(renderVerifCard).join("")
    : `<p style="color:#64748b;font-size:13px">No pending verification requests.</p>`;
}

function renderVerifCard(u) {
  const docs = u.documents || [];
  const canReview = docs.length > 0 && u.document_status !== "approved";
  return `<div class="verif-card">
    <div class="verif-card-head">
      <div>
        <strong>${esc(u.name)}</strong> <span class="badge-muted">${esc(u.role)}</span>
        <div style="font-size:12px;color:#475569;margin-top:2px">${esc(u.email)} ${u.phone ? "• " + esc(u.phone) : ""}</div>
        <div style="font-size:11.5px;color:#64748b;margin-top:2px">
          Email: ${u.email_verified ? "Verified" : "Unverified"}
          ${u.doc_submitted_at ? ` • Submitted: ${esc(u.doc_submitted_at)}` : ""}
        </div>
      </div>
      ${docBadge(u.document_status)}
    </div>
    ${u.rejection_reason ? `<div class="reject-banner">${window.icon("alert-triangle", { size: 15 })}<div><b>Last Rejection Reason:</b> ${esc(u.rejection_reason)}</div></div>` : ""}
    <div class="verif-docs">
      ${
        docs.length
          ? docs
              .map(
                d => `<div class="verif-doc-item">
                  <div>
                    <strong>${esc(d.doc_label)}</strong> (${esc(d.original_filename)})
                    <div style="font-size:11px;color:#64748b">${esc(d.verification_note || "")} • ${esc(d.uploaded_at || "")}</div>
                  </div>
                  <a class="btn btn-outline btn-xs" target="_blank" rel="noopener" href="/api/documents/${d.id}/file">
                    ${window.icon("external-link", { size: 13 })} Inspect File
                  </a>
                </div>`
              )
              .join("")
          : `<div style="font-size:12px;color:#64748b">No documents uploaded yet.</div>`
      }
    </div>
    ${
      canReview
        ? `<div class="verif-actions">
            <button type="button" class="btn btn-success btn-xs" onclick="approveVerification(${u.id})">
              ${window.icon("check", { size: 14 })} Approve Verification
            </button>
            <button type="button" class="btn btn-danger btn-xs" onclick="openRejectModal(${u.id}, '${esc(u.name).replace(/'/g, "\\'")}')">
              ${window.icon("x", { size: 14 })} Reject with Reason
            </button>
          </div>`
        : ""
    }
  </div>`;
}

async function loadVerifications() {
  const status = $("#verifStatusFilter").value;
  const rows = await api(`/api/admin/verifications?status=${encodeURIComponent(status)}`);
  const q = $("#adminSearch").value.trim().toLowerCase();
  const filtered = q ? rows.filter(u => (u.name + u.email + u.role).toLowerCase().includes(q)) : rows;
  $("#verifList").innerHTML = filtered.length
    ? filtered.map(renderVerifCard).join("")
    : `<p style="color:#64748b;font-size:13px">No verification records match this filter.</p>`;
}

window.approveVerification = async function (userId) {
  const res = await api(`/api/admin/verifications/${userId}/approve`, { method: "POST" });
  toast(res.message || "Approved");
  await Promise.all([loadOverview(), loadVerifications()]);
};

window.openRejectModal = function (userId, userName) {
  $("#rejectUserId").value = userId;
  $("#rejectUserLabel").textContent = `Rejecting verification for ${userName}`;
  $("#rejectReasonInput").value = "";
  $("#rejectModal").classList.remove("hidden");
};

async function loadUsers() {
  const role = $("#userRoleFilter").value;
  const acc = $("#userStatusFilter").value;
  const q = $("#adminSearch").value.trim();
  const params = new URLSearchParams({ role, account_status: acc });
  if (q) params.set("q", q);
  const rows = await api(`/api/admin/users?${params.toString()}`);

  $("#adminUsersTable").innerHTML = rows.length
    ? rows
        .map(u => {
          const isSuspended = u.account_status === "suspended";
          const nextStatus = isSuspended ? "active" : "suspended";
          return `<tr>
            <td><b>${esc(u.name)}</b><br><small>${esc(u.email)} ${u.phone ? "• " + esc(u.phone) : ""}</small></td>
            <td><span class="badge-muted">${esc(u.role)}</span></td>
            <td><span class="${u.email_verified ? "badge-ok" : "badge-pending"}">${u.email_verified ? "Verified" : "Unverified"}</span></td>
            <td>${docBadge(u.document_status)}</td>
            <td><span class="${isSuspended ? "badge-err" : "badge-ok"}">${esc(u.account_status)}</span></td>
            <td>${
              u.role === "admin"
                ? `<small>Protected</small>`
                : `<button type="button" class="btn ${isSuspended ? "btn-success" : "btn-danger"} btn-xs" onclick="toggleUserStatus(${u.id}, '${nextStatus}')">
                    ${window.icon(isSuspended ? "user-check" : "ban", { size: 13 })} ${isSuspended ? "Activate" : "Suspend"}
                  </button>`
            }</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="6" style="text-align:center;color:#64748b">No users found.</td></tr>`;
}

window.toggleUserStatus = async function (userId, nextStatus) {
  await api(`/api/admin/users/${userId}/status`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ account_status: nextStatus }),
  });
  toast(`Account marked ${nextStatus}`);
  loadUsers();
};

async function loadListings() {
  const cat = $("#listingCatFilter").value;
  const mod = $("#listingModFilter").value;
  const q = $("#adminSearch").value.trim();
  const params = new URLSearchParams({ cat, moderation_status: mod });
  if (q) params.set("q", q);
  const rows = await api(`/api/admin/listings?${params.toString()}`);

  $("#adminListingsTable").innerHTML = rows.length
    ? rows
        .map(l => {
          const isRemoved = l.moderation_status === "removed";
          const nextMod = isRemoved ? "approved" : "removed";
          const nextStatus = isRemoved ? "active" : "hidden";
          return `<tr>
            <td><b>${esc(l.name)}</b><br><small>${esc(l.cat.toUpperCase())} • ${esc(l.area)}</small></td>
            <td>${esc(l.owner_name)}<br><small>${esc(l.owner_email)}</small></td>
            <td>Rs ${Number(l.price || 0).toLocaleString()}</td>
            <td><span class="badge-muted">${esc(l.status || "active")}</span></td>
            <td><span class="${isRemoved ? "badge-err" : l.moderation_status === "flagged" ? "badge-pending" : "badge-ok"}">${esc(l.moderation_status || "approved")}</span></td>
            <td>${l.open_reports ? `<span class="badge-err">${l.open_reports} open</span>` : `<small>0</small>`}</td>
            <td style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn btn-outline btn-xs" onclick="moderateListing(${l.id}, '${nextStatus}', '${nextMod}')">
                ${isRemoved ? "Restore" : "Remove"}
              </button>
              <button type="button" class="btn btn-danger btn-xs" onclick="deleteAdminListing(${l.id})">
                ${window.icon("trash-2", { size: 12 })}
              </button>
            </td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="7" style="text-align:center;color:#64748b">No listings match filter.</td></tr>`;
}

window.moderateListing = async function (id, status, moderation_status) {
  await api(`/api/admin/listings/${id}/moderation`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, moderation_status }),
  });
  toast("Listing moderation updated");
  await Promise.all([loadOverview(), loadListings()]);
};

window.deleteAdminListing = async function (id) {
  if (!confirm("Permanently delete this listing?")) return;
  await api(`/api/admin/listings/${id}`, { method: "DELETE" });
  toast("Listing deleted");
  await Promise.all([loadOverview(), loadListings()]);
};

async function loadReports() {
  const status = $("#reportStatusFilter").value;
  const rows = await api(`/api/admin/reports?status=${encodeURIComponent(status)}`);
  $("#adminReportsList").innerHTML = rows.length
    ? rows
        .map(
          rp => `<div class="verif-card">
            <div class="verif-card-head">
              <div>
                <strong>${esc(rp.listing_name || "Listing #" + rp.listing_id)}</strong>
                <small style="display:block">Reported by ${esc(rp.reporter_name || "User")} (${esc(rp.reporter_email || "")}) • ${esc(rp.created_at || "")}</small>
              </div>
              <span class="${rp.status === "open" ? "badge-err" : rp.status === "resolved" ? "badge-ok" : "badge-muted"}">${esc(rp.status)}</span>
            </div>
            <p style="font-size:13px"><b>Reason:</b> ${esc(rp.reason)}</p>
            ${rp.details ? `<p style="font-size:12.5px;color:#475569;margin-top:4px">${esc(rp.details)}</p>` : ""}
            ${rp.owner_name ? `<p style="font-size:12px;color:#64748b;margin-top:4px">Owner: ${esc(rp.owner_name)} (${esc(rp.owner_email)})</p>` : ""}
            ${
              rp.status === "open"
                ? `<div class="verif-actions">
                    <button type="button" class="btn btn-outline btn-xs" onclick="resolveReport(${rp.id}, 'dismiss')">Dismiss</button>
                    <button type="button" class="btn btn-primary btn-xs" onclick="resolveReport(${rp.id}, 'hide_listing')">Hide Listing</button>
                    <button type="button" class="btn btn-danger btn-xs" onclick="resolveReport(${rp.id}, 'remove_listing')">Remove Listing</button>
                    ${rp.reported_user_id ? `<button type="button" class="btn btn-danger btn-xs" onclick="resolveReport(${rp.id}, 'suspend_owner')">Suspend Owner</button>` : ""}
                  </div>`
                : ""
            }
          </div>`
        )
        .join("")
    : `<p style="color:#64748b;font-size:13px">No reports found.</p>`;
}

window.resolveReport = async function (reportId, action) {
  await api(`/api/admin/reports/${reportId}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });
  toast("Report updated");
  await Promise.all([loadOverview(), loadReports()]);
};

document.addEventListener("DOMContentLoaded", async () => {
  $$("#adminMenu a[data-view]").forEach(a => {
    a.onclick = e => {
      e.preventDefault();
      switchAdminView(a.dataset.view);
    };
  });

  $("#adminSearch").oninput = () => {
    const active = $(".section-view.active")?.id?.replace("view-", "");
    if (active === "verifications") loadVerifications();
    if (active === "users") loadUsers();
    if (active === "listings") loadListings();
  };

  $("#verifStatusFilter").onchange = loadVerifications;
  $("#userRoleFilter").onchange = loadUsers;
  $("#userStatusFilter").onchange = loadUsers;
  $("#listingCatFilter").onchange = loadListings;
  $("#listingModFilter").onchange = loadListings;
  $("#reportStatusFilter").onchange = loadReports;

  $("#rejectForm").onsubmit = async e => {
    e.preventDefault();
    const uid = $("#rejectUserId").value;
    const reason = $("#rejectReasonInput").value.trim();
    const res = await api(`/api/admin/verifications/${uid}/reject`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason }),
    });
    closeAdminModal("rejectModal");
    toast(res.message || "Rejected");
    await Promise.all([loadOverview(), loadVerifications()]);
  };

  $("#adminLogout").onclick = async e => {
    e.preventDefault();
    await api("/api/logout", { method: "POST" });
    location.href = "login.html";
  };

  $("#rejectModal").onclick = e => {
    if (e.target.id === "rejectModal") closeAdminModal("rejectModal");
  };

  await loadOverview();
});
