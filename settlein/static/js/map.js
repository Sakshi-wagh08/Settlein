/* OpenStreetMap interactive map for Nearby Places & City Explorer */
let placesMap = null;
let placesLayer = null;
let userMarker = null;

async function initOsmPlacesMap() {
  const mapEl = document.getElementById("map");
  if (!mapEl) return;
  const L = await window.ensureLeaflet();

  placesMap = L.map("map").setView([18.5204, 73.8567], 12);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(placesMap);
  placesLayer = L.layerGroup().addTo(placesMap);

  const locBtn = document.getElementById("locateBtn");
  if (locBtn) {
    const defaultLabel = `${window.icon ? window.icon("navigation", { size: 14 }) : ""} My Location`;
    locBtn.innerHTML = defaultLabel;
    locBtn.onclick = () => {
      if (!navigator.geolocation) return alert("Geolocation not supported by your browser");
      locBtn.textContent = "Locating...";
      navigator.geolocation.getCurrentPosition(
        pos => {
          const me = [pos.coords.latitude, pos.coords.longitude];
          if (userMarker) userMarker.remove();
          userMarker = L.circleMarker(me, {
            radius: 9,
            fillColor: "#ef4444",
            color: "#fff",
            weight: 3,
            fillOpacity: 1,
          }).addTo(placesMap).bindPopup("<b>You are here</b>").openPopup();
          placesMap.setView(me, 14);
          locBtn.innerHTML = defaultLabel;
        },
        () => {
          alert("Could not get your GPS location. Please allow location access.");
          locBtn.innerHTML = defaultLabel;
        }
      );
    };
  }
}

window.renderPlacesMarkers = async function (items) {
  if (!document.getElementById("map")) return;
  if (!placesMap) await initOsmPlacesMap();
  const L = await window.ensureLeaflet();
  placesLayer.clearLayers();
  const bounds = [];
  (items || []).forEach(i => {
    if (!i.lat || !i.lng) return;
    const priceTxt = i.price ? `<b>Rs ${i.price}/${i.unit || "visit"}</b><br>` : "";
    const popup = `<div style="min-width:170px">
      <b>${i.name}</b><br>
      <small>${i.area}, Pune</small><br>
      ${priceTxt}
      <small>${i.info || ""}</small><br>
      <a target="_blank" rel="noopener" href="${window.osmDirUrl(i.lat, i.lng)}" style="color:#2563eb;font-weight:600">Directions</a>
    </div>`;
    window.makeCategoryMarker(L, i.lat, i.lng, i.cat, popup).addTo(placesLayer);
    bounds.push([i.lat, i.lng]);
  });
  if (bounds.length > 1) {
    placesMap.fitBounds(bounds, { padding: [30, 30], maxZoom: 14 });
  } else if (bounds.length === 1) {
    placesMap.setView(bounds[0], 14);
  }
};

document.addEventListener("DOMContentLoaded", () => {
  initOsmPlacesMap();
});
