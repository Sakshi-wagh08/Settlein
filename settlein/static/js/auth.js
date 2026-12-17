let mode = "login";
const $ = s => document.querySelector(s);
$("#sw").onclick = () => {
  mode = mode === "login" ? "signup" : "login";
  $("#nm").style.display = mode === "signup" ? "block" : "none";
  $("#go").textContent = mode === "signup" ? "Sign Up" : "Login";
  $("#sw").textContent = mode === "signup" ? "Have an account? Login" : "No account? Sign Up";
};
$("#go").onclick = async () => {
  const r = await fetch("/api/" + mode, {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({name: $("#nm").value, email: $("#em").value, password: $("#pw").value})});
  const d = await r.json();
  if (r.ok) location.href = "home.html"; else $("#er").textContent = d.error;
};
