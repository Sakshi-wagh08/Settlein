/* OpenStreetMap + Leaflet helper for SettleIn (zero API key required) */
(function () {
  const LEAFLET_CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
  const LEAFLET_JS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";

  const CAT_COLORS = {
    pg: "#2563eb",
    mess: "#ea580c",
    travel: "#0891b2",
    essentials: "#16a34a",
    places: "#7c3aed",
    services: "#db2777",
  };

  let loaderPromise = null;
  window.ensureLeaflet = function () {
    if (window.L) return Promise.resolve(window.L);
    if (loaderPromise) return loaderPromise;
    loaderPromise = new Promise((resolve, reject) => {
      if (!document.querySelector(`link[href="${LEAFLET_CSS}"]`)) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = LEAFLET_CSS;
        document.head.appendChild(link);
      }
      const script = document.createElement("script");
      script.src = LEAFLET_JS;
      script.onload = () => resolve(window.L);
      script.onerror = () => reject(new Error("Could not load OpenStreetMap Leaflet library"));
      document.head.appendChild(script);
    });
    return loaderPromise;
  };

  window.osmDirUrl = (lat, lng) =>
    `https://www.openstreetmap.org/directions?to=${lat}%2C${lng}#map=15/${lat}/${lng}`;

  window.osmViewUrl = (lat, lng) =>
    `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lng}#map=16/${lat}/${lng}`;

  window.makeCategoryMarker = function (L, lat, lng, cat, popupHtml) {
    const color = CAT_COLORS[cat] || "#2563eb";
    const icon = L.divIcon({
      className: "si-pin-wrap",
      html: `<div style="width:18px;height:18px;border-radius:50%;background:${color};border:3px solid #fff;box-shadow:0 2px 8px rgba(0,0,0,.35)"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });
    const marker = L.marker([lat, lng], { icon });
    if (popupHtml) marker.bindPopup(popupHtml);
    return marker;
  };

  let modalMap = null;
  window.openMapModal = async function (item) {
    if (!item || !item.lat || !item.lng) return;
    let modal = document.getElementById("siMapModal");
    if (!modal) {
      const closeIcon = window.icon ? window.icon("x", { size: 16 }) : "Close";
      const extIcon = window.icon ? window.icon("external-link", { size: 14 }) : "";
      document.body.insertAdjacentHTML(
        "beforeend",
        `<div id="siMapModal" class="si-modal hidden">
          <div class="si-modal-box">
            <div class="si-modal-head">
              <div><h3 id="siMapTitle">Location</h3><small id="siMapSub"></small></div>
              <button type="button" class="si-close" id="siMapClose" aria-label="Close map">${closeIcon}</button>
            </div>
            <div id="siModalMap" style="height:340px;border-radius:12px;margin:10px 0;background:#e8f1ff"></div>
            <div class="si-modal-foot">
              <a id="siMapExt" target="_blank" rel="noopener" class="si-btn">${extIcon} Open Full OpenStreetMap Directions</a>
            </div>
          </div>
        </div>`
      );
      modal = document.getElementById("siMapModal");
      document.getElementById("siMapClose").onclick = () => modal.classList.add("hidden");
      modal.onclick = e => { if (e.target === modal) modal.classList.add("hidden"); };
    }

    document.getElementById("siMapTitle").textContent = item.name || "Pune Location";
    document.getElementById("siMapSub").textContent = `${item.area || "Pune"} • ${item.info || ""}`;
    document.getElementById("siMapExt").href = window.osmDirUrl(item.lat, item.lng);
    modal.classList.remove("hidden");

    const L = await window.ensureLeaflet();
    if (modalMap) {
      modalMap.remove();
      modalMap = null;
    }
    setTimeout(() => {
      modalMap = L.map("siModalMap").setView([item.lat, item.lng], 15);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
      }).addTo(modalMap);
      const popup = `<b>${item.name}</b><br>${item.area || ""}<br>${item.price ? "Rs " + item.price + "/" + (item.unit || "month") : ""}`;
      window.makeCategoryMarker(L, item.lat, item.lng, item.cat, popup).addTo(modalMap).openPopup();
    }, 60);
  };
})();
