/* SettleIn Smart Chatbot Assistant */
(function () {
  if (document.getElementById("cb")) return;

  const ico = (name, size = 15) => (window.icon ? window.icon(name, { size }) : "");

  document.body.insertAdjacentHTML(
    "beforeend",
    `
    <button id="cb" type="button">${ico("message-square", 16)} Ask SettleIn</button>
    <div id="cp" class="chat-panel">
      <div class="chat-head">
        <div>
          <strong>SettleIn Assistant</strong>
          <small>PGs, Mess, Metro &amp; Bus Guide</small>
        </div>
        <button type="button" id="cc" aria-label="Close chat">${ico("x", 15)}</button>
      </div>
      <div id="cm">
        <div class="bot-msg">
          Hi! I'm your Pune relocation buddy. Ask me about PGs, mess, Metro/Bus routes, or essentials!
          <div class="chat-chips">
            <span data-msg="girls PG in Kothrud under 7000">Girls PG Kothrud</span>
            <span data-msg="veg mess in Katraj under 3000">Mess in Katraj</span>
            <span data-msg="route from Kothrud to Viman Nagar">Kothrud to Viman Nagar</span>
            <span data-msg="cheapest boys PG">Cheapest Boys PG</span>
          </div>
        </div>
      </div>
      <div class="chat-input-row">
        <input id="ci" placeholder="Ask e.g. 'route from Kothrud to Swargate'...">
        <button type="button" id="cs" aria-label="Send message">${ico("send", 14)} Send</button>
      </div>
    </div>
    `
  );

  const panel = document.getElementById("cp");
  const msgs = document.getElementById("cm");
  const input = document.getElementById("ci");

  function appendMsg(html, cls) {
    const div = document.createElement("div");
    div.className = cls;
    div.innerHTML = html;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    return div;
  }

  async function sendMessage(text) {
    const m = (text || input.value).trim();
    if (!m) return;
    input.value = "";
    appendMsg(m.replace(/</g, "&lt;"), "u-msg");
    const typing = appendMsg("Thinking...", "bot-msg typing");

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: m }),
      });
      const r = await res.json();
      typing.remove();

      let html = `<div>${r.reply || "Here is what I found:"}</div>`;
      if (r.items && r.items.length) {
        html += r.items
          .map(i => {
            const p = i.price ? `Rs ${i.price}/${i.unit || "month"}` : "Free / Nearby";
            const itemJson = JSON.stringify({
              id: i.id,
              name: i.name,
              area: i.area,
              info: i.info,
              lat: i.lat,
              lng: i.lng,
              cat: i.cat,
              price: i.price,
              unit: i.unit,
            }).replace(/'/g, "&#39;");
            return `<div class="chat-card">
              <b>${i.name}</b> <small>(${i.area})</small><br>
              <span>${p} • Rating ${i.rating || 4.2}/5</span><br>
              <div class="chat-card-acts">
                <a href="javascript:void(0)" onclick='openMapModal(${itemJson})'>${ico("map", 13)} OpenMap</a>
                <a href="javascript:void(0)" onclick="if(window.openEnquiryModal){if(!loadedItems.some(x=>x.id===${i.id}))loadedItems.push(${itemJson});openEnquiryModal(${i.id})}">${ico("mail", 13)} Enquire</a>
              </div>
            </div>`;
          })
          .join("");
      }
      if (r.routes && r.routes.length) {
        html += `<div style="margin-top:6px"><a href="travel.html" style="color:#2563eb;font-weight:600;font-size:12px">Open Full Metro &amp; Bus Route Map</a></div>`;
      }
      appendMsg(html, "bot-msg");
    } catch {
      typing.remove();
      appendMsg("Sorry, could not reach the assistant right now.", "bot-msg");
    }
  }

  document.getElementById("cb").onclick = () => {
    panel.style.display = panel.style.display === "flex" ? "none" : "flex";
    if (panel.style.display === "flex") input.focus();
  };
  document.getElementById("cc").onclick = () => {
    panel.style.display = "none";
  };
  document.getElementById("cs").onclick = () => sendMessage();
  input.onkeydown = e => {
    if (e.key === "Enter") sendMessage();
  };
  msgs.addEventListener("click", e => {
    const chip = e.target.closest(".chat-chips span");
    if (chip) sendMessage(chip.dataset.msg);
  });
})();
