/* SettleIn Authentication, Email OTP Verification & Password Reset */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

let activeView = "login"; // 'login' | 'register' | 'verify' | 'forgot'
let loginRole = "user";
let regRole = "user";
let pendingVerifyEmail = "";
let pendingResetEmail = "";

const ROLE_INFO = {
  user: {
    heading: "User Login",
    desc: "Access PGs, mess listings, maps, routes, and your profile",
    demo: false,
  },
  owner: {
    heading: "Owner Login",
    desc: "Manage your PG, mess & flat listings and verified enquiries",
    demo: true,
  },
  admin: {
    heading: "Admin Login",
    desc: "Review document verifications, monitor listings & manage users",
    demo: false,
  },
};

function emailOk(e) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(e);
}

function toast(msg, type = "") {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show " + type;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.className = "toast"), 3600);
}

function showAlert(msg, type = "err") {
  const box = $("#authAlert");
  if (!msg) {
    box.className = "alert hidden";
    box.innerHTML = "";
    return;
  }
  const iconName = type === "ok" ? "check-circle-2" : type === "info" ? "info" : "alert-circle";
  box.className = `alert ${type}`;
  box.innerHTML = `${window.icon(iconName, { size: 18 })}<span></span>`;
  box.querySelector("span").textContent = msg;
}

function mark(input, bad) {
  const f = input.closest(".field") || input;
  f.classList.toggle("error", Boolean(bad));
  return !bad;
}

function clearErrors(form) {
  $$(".error", form).forEach(e => e.classList.remove("error"));
}

function setView(view) {
  activeView = view;
  showAlert("");
  $("#loginView").classList.toggle("hidden", view !== "login");
  $("#registerView").classList.toggle("hidden", view !== "register");
  $("#verifyEmailView").classList.toggle("hidden", view !== "verify");
  $("#forgotView").classList.toggle("hidden", view !== "forgot");
  $("#mainModeTabs").classList.toggle("hidden", view !== "login" && view !== "register");

  $$("#mainModeTabs .mode").forEach(b => {
    b.classList.toggle("active", b.dataset.mode === view);
  });

  if (view === "login") {
    $("#authCardTitle").textContent = "Sign in to SettleIn";
    $("#authCardSub").textContent = "Select your account role to continue";
  } else if (view === "register") {
    $("#authCardTitle").textContent = "Create your SettleIn Account";
    $("#authCardSub").textContent = "Register as a User or Property/Mess Owner";
  } else if (view === "verify") {
    $("#authCardTitle").textContent = "Email Verification";
    $("#authCardSub").textContent = "Enter the 6-digit OTP sent to your email";
  } else if (view === "forgot") {
    $("#authCardTitle").textContent = "Password Recovery";
    $("#authCardSub").textContent = "Verify your email via OTP to set a new password";
    $("#forgotRequestForm").classList.remove("hidden");
    $("#resetPasswordForm").classList.add("hidden");
  }
}

function updateRoleUI() {
  $$("#loginRoles .role").forEach(b => b.classList.toggle("active", b.dataset.role === loginRole));
  const info = ROLE_INFO[loginRole] || ROLE_INFO.user;
  $("#loginHeading").textContent = info.heading;
  $("#loginDesc").textContent = info.desc;
  $("#demoOwnerHint").classList.toggle("hidden", !info.demo);

  $$("#registerRoles .role").forEach(b => b.classList.toggle("active", b.dataset.role === regRole));
  $("#regHeading").textContent = regRole === "owner" ? "Create Owner Account" : "Create User Account";
}

function startCooldown(btn, seconds, label) {
  let left = Math.max(1, Number(seconds) || 60);
  clearInterval(btn._timer);
  btn.disabled = true;
  btn.textContent = `Resend (${left}s)`;
  btn._timer = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(btn._timer);
      btn.disabled = false;
      btn.textContent = label || "Resend Code";
    } else {
      btn.textContent = `Resend (${left}s)`;
    }
  }, 1000);
}

/* ---------- Bindings ---------- */
$$("#mainModeTabs .mode").forEach(b => b.addEventListener("click", () => setView(b.dataset.mode)));
$("#goToRegisterBtn").addEventListener("click", () => setView("register"));
$("#goToLoginBtn").addEventListener("click", () => setView("login"));
$("#openForgotBtn").addEventListener("click", () => {
  $("#forgotEmail").value = $("#loginEmail").value.trim();
  setView("forgot");
});
$("#backFromVerifyBtn").addEventListener("click", () => setView("login"));
$("#backFromForgotBtn").addEventListener("click", () => setView("login"));
$("#backFromResetBtn").addEventListener("click", () => setView("login"));

$$("#loginRoles .role").forEach(b =>
  b.addEventListener("click", () => {
    loginRole = b.dataset.role;
    updateRoleUI();
  })
);
$$("#registerRoles .role").forEach(b =>
  b.addEventListener("click", () => {
    regRole = b.dataset.role;
    updateRoleUI();
  })
);

/* ---------- Password Eye Toggles ---------- */
$$(".eye").forEach(btn =>
  btn.addEventListener("click", () => {
    const inp = document.getElementById(btn.dataset.target);
    if (!inp) return;
    const show = inp.type === "password";
    inp.type = show ? "text" : "password";
    btn.innerHTML = window.icon(show ? "eye-off" : "eye", { size: 17 });
  })
);

/* ---------- Password Strength ---------- */
$("#regPassword").addEventListener("input", e => {
  const v = e.target.value;
  let s = 0;
  if (v.length >= 8) s++;
  if (/[A-Z]/.test(v) && /[a-z]/.test(v)) s++;
  if (/\d/.test(v)) s++;
  if (/[^A-Za-z0-9]/.test(v)) s++;
  const bars = $$("#regStrength i");
  const colors = ["#d93a3a", "#e8892b", "#d9c22b", "#15803d"];
  bars.forEach((b, idx) => (b.style.background = idx < s ? colors[s - 1] : "#e2e8f3"));
  $("#regStrengthText").textContent = v ? ["Weak", "Fair", "Good", "Strong"][Math.max(s - 1, 0)] : "";
});

/* ---------- Numeric-only OTP inputs ---------- */
["verifyOtpInput", "resetOtpInput"].forEach(id => {
  const el = document.getElementById(id);
  if (el) {
    el.addEventListener("input", () => {
      el.value = el.value.replace(/\D/g, "").slice(0, 6);
    });
  }
});

/* ---------- Login Submit ---------- */
$("#loginForm").addEventListener("submit", async e => {
  e.preventDefault();
  clearErrors(e.target);
  showAlert("");

  const emailEl = $("#loginEmail");
  const passEl = $("#loginPassword");
  const email = emailEl.value.trim().toLowerCase();
  const password = passEl.value;

  let ok = true;
  ok &= mark(emailEl, !emailOk(email));
  ok &= mark(passEl, !password);
  if (!ok) {
    showAlert("Please enter a valid email address and password.");
    return;
  }

  const btn = $("#loginSubmitBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Signing in...";

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, role: loginRole }),
    });
    const data = await res.json();
    if (!res.ok) {
      if (data.code === "EMAIL_NOT_VERIFIED") {
        pendingVerifyEmail = data.email || email;
        $("#verifyEmailDisplay").textContent = pendingVerifyEmail;
        setView("verify");
        showAlert(data.error, "info");
      } else {
        showAlert(data.error || "Login failed");
      }
      btn.disabled = false;
      btn.querySelector("span").textContent = "Login";
      return;
    }

    toast(`Welcome back, ${data.user.name}!`, "ok");
    setTimeout(() => (window.location.href = data.redirect), 400);
  } catch {
    showAlert("Network error. Please verify the server is running.");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Login";
  }
});

/* ---------- Register Submit ---------- */
$("#registerForm").addEventListener("submit", async e => {
  e.preventDefault();
  clearErrors(e.target);
  showAlert("");

  const nameEl = $("#regName");
  const emailEl = $("#regEmail");
  const passEl = $("#regPassword");
  const confEl = $("#regConfirmPassword");

  const name = nameEl.value.trim();
  const email = emailEl.value.trim().toLowerCase();
  const password = passEl.value;
  const confirmPassword = confEl.value;

  let ok = true;
  ok &= mark(nameEl, name.length < 2);
  ok &= mark(emailEl, !emailOk(email));
  ok &= mark(passEl, password.length < 8);
  ok &= mark(confEl, !confirmPassword || confirmPassword !== password);
  if (!ok) {
    showAlert("Please check your name, email, password (min 8 chars), and confirmation.");
    return;
  }

  const btn = $("#regSubmitBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Creating account & sending email...";

  try {
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        email,
        password,
        confirm_password: confirmPassword,
        role: regRole,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Registration failed.");
      btn.disabled = false;
      btn.querySelector("span").textContent = "Register & Send Verification Code";
      return;
    }

    pendingVerifyEmail = data.email || email;
    $("#verifyEmailDisplay").textContent = pendingVerifyEmail;
    $("#verifyOtpInput").value = "";
    setView("verify");
    showAlert(data.message || "Verification code sent to your email.", "ok");
    startCooldown($("#resendVerifyOtpBtn"), data.cooldown_seconds || 60, "Resend Code");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Register & Send Verification Code";
  } catch {
    showAlert("Network error while registering. Please try again.");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Register & Send Verification Code";
  }
});

/* ---------- Email OTP Verification ---------- */
$("#verifyEmailForm").addEventListener("submit", async e => {
  e.preventDefault();
  showAlert("");
  const code = $("#verifyOtpInput").value.trim();
  if (!/^\d{6}$/.test(code)) {
    showAlert("Please enter the 6-digit verification OTP.");
    return;
  }

  const btn = $("#verifyEmailBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Verifying...";

  try {
    const res = await fetch("/api/auth/verify-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: pendingVerifyEmail, otp_code: code }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Verification failed.");
      btn.disabled = false;
      btn.querySelector("span").textContent = "Verify Email & Continue to Login";
      return;
    }

    $("#loginEmail").value = pendingVerifyEmail;
    loginRole = regRole;
    updateRoleUI();
    setView("login");
    showAlert(data.message || "Email verified! You can now log in.", "ok");
    toast("Email verified successfully!", "ok");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Verify Email & Continue to Login";
  } catch {
    showAlert("Network error during email verification.");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Verify Email & Continue to Login";
  }
});

$("#resendVerifyOtpBtn").addEventListener("click", async () => {
  if (!pendingVerifyEmail) return;
  showAlert("");
  const btn = $("#resendVerifyOtpBtn");
  btn.disabled = true;
  btn.textContent = "Sending...";
  try {
    const res = await fetch("/api/auth/resend-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: pendingVerifyEmail, purpose: "register" }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Could not resend OTP.");
      if (res.status === 429 && data.retry_after) {
        startCooldown(btn, data.retry_after, "Resend Code");
      } else {
        btn.disabled = false;
        btn.textContent = "Resend Code";
      }
      return;
    }
    showAlert(data.message || "A new verification code has been sent.", "ok");
    startCooldown(btn, data.cooldown_seconds || 60, "Resend Code");
  } catch {
    showAlert("Network error sending OTP.");
    btn.disabled = false;
    btn.textContent = "Resend Code";
  }
});

/* ---------- Forgot Password & Reset ---------- */
$("#forgotRequestForm").addEventListener("submit", async e => {
  e.preventDefault();
  showAlert("");
  const emailEl = $("#forgotEmail");
  const email = emailEl.value.trim().toLowerCase();
  if (!mark(emailEl, !emailOk(email))) {
    showAlert("Please enter a valid email address.");
    return;
  }

  const btn = $("#forgotSendBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Sending reset code...";

  try {
    const res = await fetch("/api/auth/forgot-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Could not send password reset code.");
      btn.disabled = false;
      btn.querySelector("span").textContent = "Send Reset Code";
      return;
    }
    pendingResetEmail = email;
    $("#resetEmailDisplay").textContent = email;
    $("#forgotRequestForm").classList.add("hidden");
    $("#resetPasswordForm").classList.remove("hidden");
    showAlert(data.message || "Password reset code sent.", "ok");
    startCooldown($("#resendResetOtpBtn"), data.cooldown_seconds || 60, "Resend Code");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Send Reset Code";
  } catch {
    showAlert("Network error sending reset code.");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Send Reset Code";
  }
});

$("#resendResetOtpBtn").addEventListener("click", async () => {
  if (!pendingResetEmail) return;
  showAlert("");
  const btn = $("#resendResetOtpBtn");
  btn.disabled = true;
  btn.textContent = "Sending...";
  try {
    const res = await fetch("/api/auth/resend-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: pendingResetEmail, purpose: "reset" }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Could not resend reset code.");
      btn.disabled = false;
      btn.textContent = "Resend Code";
      return;
    }
    showAlert(data.message || "Reset code resent.", "ok");
    startCooldown(btn, data.cooldown_seconds || 60, "Resend Code");
  } catch {
    showAlert("Network error.");
    btn.disabled = false;
    btn.textContent = "Resend Code";
  }
});

$("#resetPasswordForm").addEventListener("submit", async e => {
  e.preventDefault();
  showAlert("");
  const code = $("#resetOtpInput").value.trim();
  const newPass = $("#resetNewPassword").value;
  const confPass = $("#resetConfirmPassword").value;

  if (!/^\d{6}$/.test(code)) {
    showAlert("Enter the 6-digit reset OTP.");
    return;
  }
  if (newPass.length < 8 || newPass !== confPass) {
    showAlert("Passwords must match and be at least 8 characters.");
    return;
  }

  const btn = $("#resetSubmitBtn");
  btn.disabled = true;
  btn.querySelector("span").textContent = "Updating password...";

  try {
    const res = await fetch("/api/auth/reset-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: pendingResetEmail,
        otp_code: code,
        new_password: newPass,
        confirm_password: confPass,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      showAlert(data.error || "Password reset failed.");
      btn.disabled = false;
      btn.querySelector("span").textContent = "Reset Password";
      return;
    }
    $("#loginEmail").value = pendingResetEmail;
    setView("login");
    showAlert(data.message || "Password reset successful. Please log in.", "ok");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Reset Password";
  } catch {
    showAlert("Network error.");
    btn.disabled = false;
    btn.querySelector("span").textContent = "Reset Password";
  }
});

updateRoleUI();
setView("login");
