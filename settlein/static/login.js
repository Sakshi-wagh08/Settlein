/* SettleIn – Real Backend Login / Registration with OTP & Document Verification */

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

let role = "bachelor";
let mode = "register";

function toast(msg, type = "") {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show " + type;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.className = "toast"), 3500);
}

const emailOk = e => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e);

function mark(input, bad) {
  const f = input.closest(".field") || input;
  f.classList.toggle("error", Boolean(bad));
  return !bad;
}

function clearErrors(form) {
  $$(".error", form).forEach(e => e.classList.remove("error"));
}

/* ---------- role + mode switching ---------- */
function render() {
  $("#bachelorPanel").classList.toggle("hidden", role !== "bachelor");
  $("#ownerPanel").classList.toggle("hidden", role !== "owner");
  $("#bachelorRegister").classList.toggle("hidden", mode !== "register");
  $("#bachelorLogin").classList.toggle("hidden", mode !== "login");
  $("#ownerRegister").classList.toggle("hidden", mode !== "register");
  $("#ownerLogin").classList.toggle("hidden", mode !== "login");
}

$$(".role").forEach(b => b.addEventListener("click", () => {
  $$(".role").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  role = b.dataset.role;
  render();
}));

$$(".mode").forEach(b => b.addEventListener("click", () => {
  $$(".mode").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  mode = b.dataset.mode;
  render();
}));

/* ---------- show / hide password ---------- */
$$(".eye").forEach(b => b.addEventListener("click", () => {
  const i = document.getElementById(b.dataset.target);
  i.type = i.type === "password" ? "text" : "password";
}));

/* ---------- password strength meter ---------- */
function bindStrength(inputId, wrapId, textId) {
  const inp = document.getElementById(inputId);
  if (!inp) return;
  inp.addEventListener("input", e => {
    const v = e.target.value;
    let s = 0;
    if (v.length >= 8) s++;
    if (/[A-Z]/.test(v) && /[a-z]/.test(v)) s++;
    if (/\d/.test(v)) s++;
    if (/[^A-Za-z0-9]/.test(v)) s++;
    const bars = $$(`#${wrapId} i`);
    const colors = ["#d93a3a", "#e8892b", "#d9c22b", "#1a9a5b"];
    bars.forEach((b, i) => (b.style.background = i < s ? colors[s - 1] : "#e2e8f3"));
    document.getElementById(textId).textContent = v ? ["Weak", "Fair", "Good", "Strong"][Math.max(s - 1, 0)] : "";
  });
}
bindStrength("bPass", "bStrength", "bStrengthText");
bindStrength("oPass", "oStrength", "oStrengthText");

/* ---------- ID type + file upload (bachelor) ---------- */
let idType = "College ID";
$$(".idbtn").forEach(b => b.addEventListener("click", () => {
  $$(".idbtn").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  idType = b.dataset.id;
}));

function validFile(file) {
  if (!file) return false;
  const okType = /\.(jpe?g|png|pdf)$/i.test(file.name);
  if (!okType) { toast("Only JPG, PNG or PDF allowed", "err"); return false; }
  if (file.size < 200) { toast("File appears empty", "err"); return false; }
  if (file.size > 5 * 1024 * 1024) { toast("File must be under 5 MB", "err"); return false; }
  return true;
}

const bFile = $("#bFile"), bUpload = $("#bUpload");
bFile.addEventListener("change", () => {
  const f = bFile.files[0];
  if (f && validFile(f)) {
    bUpload.classList.add("done");
    $("#bUploadTitle").textContent = `✓ ${f.name} (${Math.round(f.size / 1024)} KB)`;
  } else {
    bFile.value = "";
    bUpload.classList.remove("done");
    $("#bUploadTitle").textContent = "Upload Document (Drag & Drop or Click)";
  }
});
["dragover", "dragenter"].forEach(ev => bUpload.addEventListener(ev, e => { e.preventDefault(); bUpload.classList.add("drag"); }));
["dragleave", "drop"].forEach(ev => bUpload.addEventListener(ev, e => { e.preventDefault(); bUpload.classList.remove("drag"); }));
bUpload.addEventListener("drop", e => {
  if (e.dataTransfer.files[0]) {
    bFile.files = e.dataTransfer.files;
    bFile.dispatchEvent(new Event("change"));
  }
});

/* ---------- owner document boxes ---------- */
$$(".doc").forEach(box => {
  const input = $("input", box);
  input.addEventListener("change", () => {
    const f = input.files[0];
    if (f && validFile(f)) {
      box.classList.add("done");
      $(".d-file", box).textContent = `✓ ${f.name}`;
    } else {
      input.value = "";
      box.classList.remove("done");
      $(".d-file", box).textContent = "";
    }
  });
});

/* ---------- mess section enabled only for Mess owners ---------- */
function updateMessState() {
  const isMess = $("#oType").value === "Mess" ||
    $$("#oServices input").some(c => c.value === "Mess" && c.checked);
  $("#messBox").classList.toggle("disabled", !isMess);
  $("#messHead").classList.toggle("disabled", !isMess);
}
$("#oType").addEventListener("change", () => {
  $$("#oServices input").forEach(c => { if (c.value === $("#oType").value) c.checked = true; });
  updateMessState();
});
$$("#oServices input").forEach(c => c.addEventListener("change", updateMessState));
updateMessState();

/* ---------- Real Backend OTP ---------- */
const otpState = {
  b: { verified: false },
  o: { verified: false },
  bl: { verified: false },
  ol: { verified: false }
};

function setupOtp(key, emailId, otpId, btnId, hintId, purpose) {
  const btn = document.getElementById(btnId);
  const hint = document.getElementById(hintId);
  const otpInput = document.getElementById(otpId);
  let timer = null;

  btn.addEventListener("click", async () => {
    const emailEl = document.getElementById(emailId);
    const email = emailEl.value.trim().toLowerCase();
    if (!emailOk(email)) {
      mark(emailEl, true);
      toast("Enter a valid email address first", "err");
      return;
    }
    mark(emailEl, false);
    btn.disabled = true;
    btn.textContent = "Sending...";

    try {
      const res = await fetch("/api/otp/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, purpose })
      });
      const data = await res.json();
      if (!res.ok) {
        hint.className = "hint bad";
        hint.textContent = data.error || "Could not send OTP";
        toast(data.error || "Could not send OTP", "err");
        btn.disabled = false;
        btn.textContent = "Send OTP";
        return;
      }

      otpState[key].verified = false;
      hint.className = "hint ok";
      hint.textContent = data.demo_otp
        ? `OTP sent! (Local preview OTP: ${data.demo_otp} — valid 5 min)`
        : `${data.message} (valid 5 min)`;
      toast("OTP sent successfully!", "ok");

      let left = 30;
      clearInterval(timer);
      timer = setInterval(() => {
        btn.textContent = `Resend ${left--}s`;
        if (left < 0) {
          clearInterval(timer);
          btn.disabled = false;
          btn.textContent = "Resend OTP";
        }
      }, 1000);
    } catch {
      hint.className = "hint bad";
      hint.textContent = "Server error sending OTP";
      btn.disabled = false;
      btn.textContent = "Send OTP";
    }
  });

  otpInput.addEventListener("input", async () => {
    otpInput.value = otpInput.value.replace(/\D/g, "");
    otpState[key].verified = false;
    if (otpInput.value.length !== 6) return;

    const email = document.getElementById(emailId).value.trim().toLowerCase();
    try {
      const res = await fetch("/api/otp/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, code: otpInput.value, purpose })
      });
      const data = await res.json();
      if (res.ok && data.verified) {
        otpState[key].verified = true;
        hint.className = "hint ok";
        hint.textContent = "✓ OTP verified by server";
      } else {
        otpState[key].verified = false;
        hint.className = "hint bad";
        hint.textContent = data.error || "Invalid OTP";
      }
    } catch {
      hint.className = "hint bad";
      hint.textContent = "Could not verify OTP";
    }
  });
}

setupOtp("b", "bEmail", "bOtp", "bSendOtp", "bOtpHint", "register");
setupOtp("o", "oEmail", "oOtp", "oSendOtp", "oOtpHint", "register");
setupOtp("bl", "blEmail", "blOtp", "blSendOtp", "blOtpHint", "login");
setupOtp("ol", "olEmail", "olOtp", "olSendOtp", "olOtpHint", "login");

/* ---------- Login OTP vs Password Toggles ---------- */
const loginMode = { bachelor: "password", owner: "password" };

function bindLoginToggle(roleKey, btnId, passWrapId, otpWrapId) {
  const btn = document.getElementById(btnId);
  btn.addEventListener("click", () => {
    const useOtp = loginMode[roleKey] === "password";
    loginMode[roleKey] = useOtp ? "otp" : "password";
    document.getElementById(passWrapId).classList.toggle("hidden", useOtp);
    document.getElementById(otpWrapId).classList.toggle("hidden", !useOtp);
    btn.textContent = useOtp ? "Use Password Login instead" : "Use OTP Login instead";
  });
}
bindLoginToggle("bachelor", "blToggleOtp", "blPassWrap", "blOtpWrap");
bindLoginToggle("owner", "olToggleOtp", "olPassWrap", "olOtpWrap");

/* ---------- Bachelor Register Submit ---------- */
$("#bachelorRegister").addEventListener("submit", async e => {
  e.preventDefault();
  const f = e.target;
  clearErrors(f);

  const name = $("#bName"), age = $("#bAge"), gender = $("#bGender"),
        phone = $("#bPhone"), email = $("#bEmail"), pass = $("#bPass"), otp = $("#bOtp");

  let ok = true;
  ok &= mark(name, name.value.trim().length < 3);
  ok &= mark(age, !(Number(age.value) >= 16 && Number(age.value) <= 60));
  ok &= mark(gender, !gender.value);
  ok &= mark(email, !emailOk(email.value.trim()));
  ok &= mark(pass, pass.value.length < 8);
  if (!ok) return toast("Please fill all details correctly", "err");

  if (!bFile.files[0]) {
    bUpload.style.borderColor = "var(--err)";
    return toast(`Upload your ${idType} for document verification`, "err");
  }
  if (otp.value.trim().length !== 6 || !otpState.b.verified) {
    return toast("Please send & verify your 6-digit OTP first", "err");
  }

  const fd = new FormData();
  fd.append("name", name.value.trim());
  fd.append("age", age.value);
  fd.append("gender", gender.value);
  fd.append("phone", phone.value.trim());
  fd.append("email", email.value.trim().toLowerCase());
  fd.append("password", pass.value);
  fd.append("id_type", idType);
  fd.append("otp_code", otp.value.trim());
  fd.append("id_file", bFile.files[0]);

  const btn = $("#bRegBtn");
  btn.disabled = true;
  btn.textContent = "Verifying & Creating Account...";

  try {
    const res = await fetch("/api/auth/register/bachelor", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || "Registration failed", "err");
      btn.disabled = false;
      btn.textContent = "Verify & Continue to Home →";
      return;
    }
    toast("Account & documents verified! Opening Home...", "ok");
    setTimeout(() => (window.location.href = data.redirect || "home.html"), 700);
  } catch {
    toast("Network error. Is the server running?", "err");
    btn.disabled = false;
    btn.textContent = "Verify & Continue to Home →";
  }
});

/* ---------- Owner Register Submit ---------- */
$("#ownerRegister").addEventListener("submit", async e => {
  e.preventDefault();
  const f = e.target;
  clearErrors(f);

  const name = $("#oName"), phone = $("#oPhone"), email = $("#oEmail"), pass = $("#oPass"),
        type = $("#oType"), area = $("#oArea"), prop = $("#oProp"), addr = $("#oAddr"), otp = $("#oOtp");

  let ok = true;
  ok &= mark(name, name.value.trim().length < 2);
  ok &= mark(phone, phone.value.trim().length < 8);
  ok &= mark(email, !emailOk(email.value.trim()));
  ok &= mark(pass, pass.value.length < 8);
  ok &= mark(type, !type.value);
  ok &= mark(area, !area.value);
  ok &= mark(prop, prop.value.trim().length < 2);
  ok &= mark(addr, addr.value.trim().length < 4);
  if (!ok) return toast("Please fill all required owner & property details", "err");

  const services = $$("#oServices input:checked").map(c => c.value);
  if (!services.length) services.push(type.value);

  const docFiles = {};
  $$(".doc").forEach(box => {
    const inp = $("input", box);
    if (inp.files[0]) docFiles[box.dataset.doc] = inp.files[0];
  });

  if (!docFiles.idproof) return toast("Property Identity Proof is required", "err");
  if ((services.includes("PG") || type.value === "PG") && !docFiles.pgreg) {
    return toast("Upload PG Registration Documents", "err");
  }
  if ((services.includes("Flat") || type.value === "Flat") && !docFiles.flat) {
    return toast("Upload Flat Ownership Proof", "err");
  }
  const isMess = services.includes("Mess") || type.value === "Mess";
  if (isMess && (!$("#messDetail").value.trim() || !docFiles.mess)) {
    return toast("Enter mess details and upload Mess FSSAI/Licence proof", "err");
  }
  if (otp.value.trim().length !== 6 || !otpState.o.verified) {
    return toast("Please send & verify your 6-digit OTP first", "err");
  }

  const fd = new FormData();
  fd.append("name", name.value.trim());
  fd.append("phone", phone.value.trim());
  fd.append("email", email.value.trim().toLowerCase());
  fd.append("password", pass.value);
  fd.append("property_type", type.value);
  fd.append("area", area.value);
  fd.append("property_name", prop.value.trim());
  fd.append("price", $("#oPrice").value || "0");
  fd.append("sharing_type", $("#oSharing").value.trim());
  fd.append("address", addr.value.trim());
  fd.append("amenities", $("#oAmenities").value.trim());
  fd.append("services", JSON.stringify(services));
  fd.append("mess_detail", isMess ? $("#messDetail").value.trim() : "");
  fd.append("otp_code", otp.value.trim());

  Object.entries(docFiles).forEach(([key, file]) => fd.append(key, file));

  const btn = $("#oRegBtn");
  btn.disabled = true;
  btn.textContent = "Verifying Docs & Setting Up Dashboard...";

  try {
    const res = await fetch("/api/auth/register/owner", { method: "POST", body: fd });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || "Owner registration failed", "err");
      btn.disabled = false;
      btn.textContent = "Submit, Verify & Open Owner Dashboard →";
      return;
    }
    toast("Owner verified! Opening your Dashboard...", "ok");
    setTimeout(() => (window.location.href = data.redirect || "owner.html"), 700);
  } catch {
    toast("Network error. Is the server running?", "err");
    btn.disabled = false;
    btn.textContent = "Submit, Verify & Open Owner Dashboard →";
  }
});

/* ---------- Real Logins (Bachelor & Owner) ---------- */
async function submitLogin(wantedRole, emailEl, passEl, otpEl) {
  const email = emailEl.value.trim().toLowerCase();
  const useOtp = loginMode[wantedRole] === "otp";

  if (!emailOk(email)) {
    mark(emailEl, true);
    return toast("Enter a valid email address", "err");
  }
  mark(emailEl, false);

  const payload = { email, role: wantedRole };
  if (useOtp) {
    if (otpEl.value.trim().length !== 6) return toast("Enter the 6-digit OTP", "err");
    payload.otp_code = otpEl.value.trim();
  } else {
    if (!passEl.value) {
      mark(passEl, true);
      return toast("Enter your password", "err");
    }
    mark(passEl, false);
    payload.password = passEl.value;
  }

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    if (!res.ok) {
      toast(data.error || "Login failed", "err");
      return;
    }
    toast(`Welcome back, ${data.user.name}!`, "ok");
    setTimeout(() => (window.location.href = data.redirect), 600);
  } catch {
    toast("Network error. Please try again.", "err");
  }
}

$("#bachelorLogin").addEventListener("submit", e => {
  e.preventDefault();
  submitLogin("bachelor", $("#blEmail"), $("#blPass"), $("#blOtp"));
});

$("#ownerLogin").addEventListener("submit", e => {
  e.preventDefault();
  submitLogin("owner", $("#olEmail"), $("#olPass"), $("#olOtp"));
});

render();
