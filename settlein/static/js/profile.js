/* SettleIn Profile & Document Verification Logic */
(function () {
  const $ = s => document.querySelector(s);

  const DOC_STATUS_META = {
    not_submitted: {
      label: "Not Submitted",
      cls: "pill-muted",
      icon: "file-text",
      desc: "Upload a valid government or college identity document to unlock direct enquiries with PG and mess owners.",
    },
    pending_review: {
      label: "Pending Review",
      cls: "pill-warn",
      icon: "clock",
      desc: "Your document has been received and is awaiting administrator review. Editing is locked during review.",
    },
    approved: {
      label: "Approved",
      cls: "pill-ok",
      icon: "check-circle-2",
      desc: "Your identity is verified! You can send direct enquiries to PG and mess owners across SettleIn.",
    },
    rejected: {
      label: "Rejected",
      cls: "pill-err",
      icon: "x-circle",
      desc: "Your previous submission was rejected. Review the reason below and upload a clear, valid document.",
    },
  };

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function populateDocTypes(role) {
    const sel = $("#docTypeSelect");
    const opts =
      role === "owner"
        ? [
            ["property_proof", "Property Ownership / Rental Agreement"],
            ["pg_registration", "PG Registration Certificate"],
            ["fssai_licence", "FSSAI / Mess Licence"],
            ["aadhaar", "Aadhaar Card"],
            ["pan", "PAN Card"],
          ]
        : [
            ["college_id", "College / University ID"],
            ["aadhaar", "Aadhaar Card"],
            ["pan", "PAN Card"],
            ["driving_license", "Driving License"],
            ["passport", "Passport"],
          ];
    sel.innerHTML = opts.map(([val, lbl]) => `<option value="${val}">${esc(lbl)}</option>`).join("");
  }

  function renderProfile(u) {
    const docStatus = u.document_status || "not_submitted";
    const meta = DOC_STATUS_META[docStatus] || DOC_STATUS_META.not_submitted;
    const emailOk = Boolean(u.email_verified);
    const canEnquire = Boolean(u.can_enquire);

    $("#profRoleTag").textContent = u.role === "owner" ? "Owner" : u.role === "admin" ? "Admin" : "User (Bachelor / Tenant)";
    $("#profEmailText").textContent = u.email || "-";
    $("#emailVerifiedPill").className = `status-pill ${emailOk ? "pill-ok" : "pill-warn"}`;
    $("#emailVerifiedPill").innerHTML = `${window.icon(emailOk ? "check-circle-2" : "clock", { size: 14 })}<span>${emailOk ? "Email Verified" : "Email Unverified"}</span>`;

    $("#overallBadgeWrap").innerHTML = `<span class="status-pill lg ${canEnquire ? "pill-ok" : "pill-warn"}">
      ${window.icon(canEnquire ? "shield-check" : "shield-alert", { size: 16 })}
      <span>${canEnquire ? "Verified for Direct Enquiries" : "Verification Incomplete"}</span>
    </span>`;

    $("#vpSummaryText").textContent = canEnquire
      ? "All verification steps are complete. You can directly enquire with PG and mess owners."
      : "Complete email and administrator document verification to unlock direct enquiries. Searching, filtering, maps, and route finding remain fully available.";

    const steps = [
      {
        title: "1. Email Verification",
        done: emailOk,
        state: emailOk ? "Completed" : "Pending",
      },
      {
        title: "2. Document Submission",
        done: docStatus === "pending_review" || docStatus === "approved",
        state:
          docStatus === "approved" || docStatus === "pending_review"
            ? "Submitted"
            : docStatus === "rejected"
            ? "Resubmission Required"
            : "Not Submitted",
      },
      {
        title: "3. Admin Approval",
        done: docStatus === "approved",
        state: meta.label,
      },
      {
        title: "4. Direct Enquiries",
        done: canEnquire,
        state: canEnquire ? "Unlocked" : "Locked",
      },
    ];

    $("#vpSteps").innerHTML = steps
      .map(
        st => `<div class="vp-step ${st.done ? "done" : ""}">
          ${window.icon(st.done ? "check-circle-2" : "clock", { size: 16 })}
          <div><strong>${esc(st.title)}</strong><small>${esc(st.state)}</small></div>
        </div>`
      )
      .join("");

    // Form values
    $("#profName").value = u.name || "";
    $("#profPhone").value = u.phone || "";
    $("#profAge").value = u.age || "";
    $("#profGender").value = u.gender || "";
    $("#profAddress").value = u.address || "";

    // Document status section
    $("#docStatusPill").className = `status-pill ${meta.cls}`;
    $("#docStatusPill").innerHTML = `${window.icon(meta.icon, { size: 14 })}<span>${meta.label}</span>`;

    $("#docStatusBanner").className = `doc-banner ${meta.cls}`;
    $("#docStatusBanner").innerHTML = `${window.icon(meta.icon, { size: 18 })}<div><strong>${meta.label}</strong><p>${meta.desc}</p></div>`;

    if (docStatus === "rejected" && u.rejection_reason) {
      $("#rejectionBox").classList.remove("hidden");
      $("#rejectionReasonText").textContent = u.rejection_reason;
    } else {
      $("#rejectionBox").classList.add("hidden");
    }

    const canUpload = emailOk && (docStatus === "not_submitted" || docStatus === "rejected") && u.role !== "admin";
    $("#docUploadForm").classList.toggle("hidden", !canUpload);

    if (!canUpload && u.role !== "admin") {
      $("#docLockedNotice").classList.remove("hidden");
      if (!emailOk) {
        $("#docLockedNotice").innerHTML = `${window.icon("alert-circle", { size: 16 })}<span>Please verify your email address before uploading documents.</span>`;
      } else if (docStatus === "pending_review") {
        $("#docLockedNotice").innerHTML = `${window.icon("clock", { size: 16 })}<span>Your documents are currently pending administrator review. You cannot modify a pending submission.</span>`;
      } else {
        $("#docLockedNotice").innerHTML = `${window.icon("check-circle-2", { size: 16 })}<span>Your document verification is approved and locked against changes.</span>`;
      }
    } else {
      $("#docLockedNotice").classList.add("hidden");
    }

    if (docStatus === "rejected") {
      $("#docSubmitBtn").innerHTML = `${window.icon("refresh-cw", { size: 16 })} Resubmit Document for Review`;
    } else {
      $("#docSubmitBtn").innerHTML = `${window.icon("upload", { size: 16 })} Submit Document for Review`;
    }

    populateDocTypes(u.role);

    const docs = u.documents || [];
    $("#docHistoryList").innerHTML = docs.length
      ? docs
          .map(d => {
            const st = d.status || "pending_review";
            const pillCls = st === "approved" || st === "verified" ? "pill-ok" : st === "rejected" ? "pill-err" : "pill-warn";
            const label = st === "approved" || st === "verified" ? "Approved" : st === "rejected" ? "Rejected" : "Pending Review";
            return `<div class="doc-item">
              <div>
                <div class="doc-item-top">
                  <strong>${esc(d.doc_label)}</strong>
                  <span class="status-pill ${pillCls}">${label}</span>
                </div>
                <small>${esc(d.original_filename)} • ${esc(d.verification_note || "")}</small>
                <small>Uploaded: ${esc(d.uploaded_at || "")}${d.rejection_reason ? ` • Reason: ${esc(d.rejection_reason)}` : ""}</small>
              </div>
              <a class="act-btn" target="_blank" rel="noopener" href="/api/documents/${d.id}/file">
                ${window.icon("external-link", { size: 14 })} View
              </a>
            </div>`;
          })
          .join("")
      : `<div class="empty-inline">No documents submitted yet.</div>`;

    const notes = u.notifications || [];
    $("#profileNotifications").innerHTML = notes.length
      ? notes
          .map(
            n => `<div class="note-row">
              ${window.icon(n.kind === "approval" ? "check-circle-2" : n.kind === "warning" ? "alert-triangle" : "bell", { size: 16 })}
              <div>
                <p>${esc(n.message)}</p>
                <small>${esc(n.created_at || "")}</small>
              </div>
            </div>`
          )
          .join("")
      : `<div class="empty-inline">No verification or enquiry updates yet.</div>`;
  }

  async function loadProfile() {
    const res = await fetch("/api/profile");
    if (res.status === 401) {
      location.href = "login.html";
      return;
    }
    const data = await res.json();
    renderProfile(data);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const dz = $("#docDropzone");
    const fi = $("#docFileInput");

    fi.addEventListener("change", () => {
      const f = fi.files[0];
      if (!f) {
        dz.classList.remove("done");
        $("#docFileTitle").textContent = "Click to choose or drag and drop document";
        return;
      }
      if (!/\.(jpe?g|png|pdf)$/i.test(f.name)) {
        fi.value = "";
        window.showToast?.("Only JPG, PNG, or PDF files are allowed", true);
        return;
      }
      if (f.size > 5 * 1024 * 1024) {
        fi.value = "";
        window.showToast?.("File exceeds 5 MB limit", true);
        return;
      }
      dz.classList.add("done");
      $("#docFileTitle").textContent = `${f.name} (${Math.round(f.size / 1024)} KB)`;
    });

    ["dragover", "dragenter"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.add("drag"); }));
    ["dragleave", "drop"].forEach(ev => dz.addEventListener(ev, e => { e.preventDefault(); dz.classList.remove("drag"); }));
    dz.addEventListener("drop", e => {
      if (e.dataTransfer.files[0]) {
        fi.files = e.dataTransfer.files;
        fi.dispatchEvent(new Event("change"));
      }
    });

    $("#profileForm").addEventListener("submit", async e => {
      e.preventDefault();
      const btn = $("#saveProfBtn");
      btn.disabled = true;
      try {
        const res = await fetch("/api/profile", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: $("#profName").value.trim(),
            phone: $("#profPhone").value.trim(),
            age: $("#profAge").value ? Number($("#profAge").value) : "",
            gender: $("#profGender").value,
            address: $("#profAddress").value.trim(),
          }),
        });
        const d = await res.json();
        if (!res.ok) {
          window.showToast?.(d.error || "Could not update profile", true);
        } else {
          window.showToast?.("Profile updated successfully");
          await loadProfile();
        }
      } finally {
        btn.disabled = false;
      }
    });

    $("#docUploadForm").addEventListener("submit", async e => {
      e.preventDefault();
      const f = fi.files[0];
      if (!f) {
        window.showToast?.("Please select a document file to upload", true);
        return;
      }
      const sel = $("#docTypeSelect");
      const fd = new FormData();
      fd.append("doc_type", sel.value);
      fd.append("doc_label", sel.options[sel.selectedIndex]?.text || sel.value);
      fd.append("file", f);

      const btn = $("#docSubmitBtn");
      btn.disabled = true;
      try {
        const res = await fetch("/api/profile/documents", { method: "POST", body: fd });
        const d = await res.json();
        if (!res.ok) {
          window.showToast?.(d.error || "Document upload failed", true);
        } else {
          fi.value = "";
          dz.classList.remove("done");
          $("#docFileTitle").textContent = "Click to choose or drag and drop document";
          window.showToast?.(d.message || "Document submitted for review");
          await loadProfile();
        }
      } finally {
        btn.disabled = false;
      }
    });

    loadProfile();
  });
})();
