import os
import sys
import json
from concurrent.futures import ThreadPoolExecutor

import requests
from PyQt5.QtWidgets import (QApplication, QPushButton, QVBoxLayout, QHBoxLayout,
                             QWidget, QLabel, QLineEdit)
from PyQt5.QtCore import Qt, QObject, QFile, QIODevice, QUrl, pyqtSignal, pyqtSlot
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWebChannel import QWebChannel

API_KEY = os.environ.get("OPENWEATHER_API_KEY", "")
CARTO_API_KEY = os.environ.get("CARTO_API_KEY", "")
WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
GEOCODE_URL = "https://api.openweathermap.org/geo/1.0/direct"

if not API_KEY or not CARTO_API_KEY:
    sys.exit("OPENWEATHER_API_KEY ve CARTO_API_KEY ortam degiskenleri tanimli olmali (README.md).")

# OpenWeatherMap icon code prefix -> emoji for the side panel.
WEATHER_EMOJI = {
    "01": "☀️", "02": "🌤️", "03": "☁️", "04": "☁️", "09": "🌧️",
    "10": "🌦️", "11": "⛈️", "13": "❄️", "50": "🌫️",
}


def http_error_message(status_code):
    match status_code:
        case 400:
            return "Bad Request. Please check your input."
        case 401:
            return "Invalid API key. Please check your API key."
        case 403:
            return "Forbidden Access. You might not have permission to access this resource."
        case 404:
            return "City not found. Please check the city name."
        case 429:
            return "Too Many Requests. Please slow down a bit."
        case 500:
            return "Internal Server Error. Please try again later."
        case 502:
            return "Bad Gateway. Please try again later."
        case 503:
            return "Service Unavailable. Please try again later."
        case 504:
            return "Gateway Timeout. Please try again later."
        case _:
            return f"HTTP Error: {status_code}. Please try again later."


def fetch_json(url, params):
    """GET a URL and return (data, error_message)."""
    try:
        response = requests.get(url, params={**params, "appid": API_KEY}, timeout=8)
        response.raise_for_status()
        return response.json(), None
    except requests.exceptions.HTTPError:
        return None, http_error_message(response.status_code)
    except requests.exceptions.ConnectionError:
        return None, "Connection Error. Please check your internet connection."
    except requests.exceptions.Timeout:
        return None, "Request Timeout. Please try again later."
    except requests.exceptions.TooManyRedirects:
        return None, "Too Many Redirects. Please check the URL."
    except requests.exceptions.RequestException as e:
        return None, f"An error occurred: {e}"


class Bridge(QObject):
    """Connects the Qt side panel with the map's JavaScript.

    JS calls the slots; results come back via signals. Network work runs in a
    thread pool; emitting from a worker thread is safe, Qt queues it onto the GUI thread.
    """

    weatherReady = pyqtSignal(str)   # -> JS: weather for a hover/pin request (JSON)
    placeFound = pyqtSignal(str)     # -> JS: geocoded city to fly to and pin (JSON)
    panelWeather = pyqtSignal(str)   # -> panel: weather of the active pin (JSON)
    searchFailed = pyqtSignal(str)   # -> panel: error message from a city search

    def __init__(self):
        super().__init__()
        self.pool = ThreadPoolExecutor(max_workers=4)

    def search_place(self, query):
        self.pool.submit(self._search_job, query)

    @pyqtSlot(int, float, float)
    def getWeatherAt(self, request_id, lat, lon):
        self.pool.submit(self._weather_job, request_id, lat, lon)

    @pyqtSlot(str)
    def showInPanel(self, raw):
        self.panelWeather.emit(raw)

    def _weather_job(self, request_id, lat, lon):
        data, error = fetch_json(WEATHER_URL, {"lat": lat, "lon": lon, "units": "metric"})
        payload = {"id": request_id, "lat": lat, "lon": lon}
        if error:
            payload["error"] = error
        else:
            payload.update({
                "name": data.get("name") or "",
                "country": data.get("sys", {}).get("country", ""),
                "temp": data["main"]["temp"],
                "feels_like": data["main"]["feels_like"],
                "humidity": data["main"]["humidity"],
                "wind": data.get("wind", {}).get("speed", 0),
                "description": data["weather"][0]["description"],
                "icon": data["weather"][0]["icon"],
            })
        self.weatherReady.emit(json.dumps(payload))

    def _search_job(self, query):
        data, error = fetch_json(GEOCODE_URL, {"q": query, "limit": 1})
        if error:
            self.searchFailed.emit(error)
        elif not data:
            self.searchFailed.emit(f"City “{query}” not found. Please check the city name.")
        else:
            place = data[0]
            self.placeFound.emit(json.dumps({
                "lat": place["lat"], "lon": place["lon"],
                "name": place.get("name", query), "country": place.get("country", ""),
            }))


def load_qwebchannel_js():
    f = QFile(":/qtwebchannel/qwebchannel.js")
    f.open(QIODevice.ReadOnly)
    js = bytes(f.readAll()).decode("utf-8")
    f.close()
    return js


MAP_HTML = r"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>__QWEBCHANNEL_JS__</script>
<style>
  html, body, #map { margin: 0; height: 100%; background: #F4F0E2;
                     font-family: -apple-system, "Helvetica Neue", sans-serif; }
  .leaflet-popup-content-wrapper, .leaflet-popup-tip, .leaflet-tooltip.wx-tip {
    background: #F4F0E2; border: 1px solid #619DC6; color: #3E4A54;
  }
  .leaflet-tooltip.wx-tip::before { border-top-color: #619DC6; }
  .wx { min-width: 170px; line-height: 1.35; }
  .wx .place { font-weight: 600; font-size: 14px; color: #619DC6; }
  .wx .row { display: flex; align-items: center; }
  .wx .temp { font-size: 24px; font-weight: 600; color: #3E4A54; }
  .wx .desc { text-transform: capitalize; color: #5B6B78; }
  .wx .meta { color: #7A8893; font-size: 12px; }
  .wx .err { color: #C0392B; }
  .wx img { width: 50px; height: 50px; margin: -6px 0 -6px -8px; }
  .hint { position: absolute; bottom: 24px; left: 12px; z-index: 1000; background: rgba(244,240,226,.92);
          border: 1px solid #A6C8E2; padding: 4px 8px; border-radius: 4px; font-size: 12px; color: #5B6B78; }
</style>
</head>
<body>
<div id="map"></div>
<div class="hint">Hover anywhere for weather · click to pin · right-click a pin to remove</div>
<script>
const map = L.map('map', { worldCopyJump: true, minZoom: 2 }).setView([30, 10], 2);
L.tileLayer('https://basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png?key=__CARTO_API_KEY__', {
  attribution: '&copy; OpenStreetMap contributors &copy; CARTO', maxZoom: 18
}).addTo(map);

const PIN_STYLE = { radius: 8, color: '#619DC6', weight: 3, fillColor: '#A6C8E2',
                    fillOpacity: 0.95, bubblingMouseEvents: false };
const hoverTip = L.tooltip({ direction: 'top', offset: [0, -10], opacity: 0.97, className: 'wx-tip' });
const cache = new Map();          // "lat,lon" (rounded) -> weather payload
const pending = new Map();        // request id -> {kind, latlng, marker, label, k}
let bridge = null, nextId = 1, hoverTimer = null, hoverId = 0;

function key(lat, lon) { return lat.toFixed(1) + ',' + lon.toFixed(1); }
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }

function render(w) {
  if (w.error) return `<div class="wx err">${esc(w.error)}</div>`;
  const place = w.name ? `${w.name}${w.country ? ', ' + w.country : ''}`
                       : `${w.lat.toFixed(2)}°, ${w.lon.toFixed(2)}°`;
  return `<div class="wx">
    <div class="place">${esc(place)}</div>
    <div class="row"><img src="https://openweathermap.org/img/wn/${w.icon}@2x.png">
      <span class="temp">${Math.round(w.temp)}°C</span></div>
    <div class="desc">${esc(w.description)}</div>
    <div class="meta">Feels like ${Math.round(w.feels_like)}°C · Humidity ${w.humidity}% · Wind ${w.wind} m/s</div>
  </div>`;
}

function request(latlng, kind, marker, label) {
  const lon = L.Util.wrapNum(latlng.lng, [-180, 180], true);
  const k = key(latlng.lat, lon);
  if (cache.has(k)) { deliver(cache.get(k), kind, latlng, marker, label); return 0; }
  const id = nextId++;
  pending.set(id, { kind, latlng, marker, label, k });
  bridge.getWeatherAt(id, latlng.lat, lon);
  return id;
}

function deliver(w, kind, latlng, marker, label) {
  if (label && !w.error) w = Object.assign({}, w, label);   // prefer the searched city's name
  if (kind === 'hover') { hoverTip.setLatLng(latlng).setContent(render(w)).addTo(map); return; }
  marker.wx = w;
  marker.setPopupContent(render(w)).openPopup();
  bridge.showInPanel(JSON.stringify(w));
}

// Hover: wait until the cursor rests ~350 ms, then fetch.
map.on('mousemove', e => {
  clearTimeout(hoverTimer);
  if (map.hasLayer(hoverTip)) hoverTip.setLatLng(e.latlng);
  hoverTimer = setTimeout(() => {
    if (!bridge) return;
    hoverTip.setLatLng(e.latlng).setContent('<div class="wx">Loading…</div>').addTo(map);
    hoverId = request(e.latlng, 'hover');
  }, 350);
});
map.on('mouseout', () => { clearTimeout(hoverTimer); hoverId = 0; map.removeLayer(hoverTip); });

// Click: drop a pin; its weather also goes to the side panel.
function pin(latlng, label) {
  const m = L.circleMarker(latlng, PIN_STYLE).addTo(map)
    .bindPopup('<div class="wx">Loading…</div>').openPopup();
  m.on('contextmenu', () => map.removeLayer(m));
  m.on('popupopen', () => { if (m.wx) bridge.showInPanel(JSON.stringify(m.wx)); });
  request(latlng, 'pin', m, label);
}
map.on('click', e => { if (!bridge) return; map.removeLayer(hoverTip); pin(e.latlng); });

new QWebChannel(qt.webChannelTransport, channel => {
  bridge = channel.objects.bridge;

  bridge.weatherReady.connect(raw => {
    const w = JSON.parse(raw);
    const p = pending.get(w.id);
    if (!p) return;
    pending.delete(w.id);
    if (!w.error) cache.set(p.k, w);
    if (p.kind === 'hover') { if (w.id === hoverId) deliver(w, 'hover', p.latlng); }
    else deliver(w, 'pin', p.latlng, p.marker, p.label);
  });

  // City searched from the side panel: fly there, then pin it.
  bridge.placeFound.connect(raw => {
    const r = JSON.parse(raw);
    const ll = L.latLng(r.lat, r.lon);
    let done = false;
    const drop = () => { if (!done) { done = true; pin(ll, { name: r.name, country: r.country }); } };
    map.once('moveend', drop);
    setTimeout(drop, 1800);   // in case the map was already there and no move happens
    map.flyTo(ll, 9, { duration: 1.5 });
  });
});
</script>
</body>
</html>
"""


class WeatherApp(QWidget):
    def __init__(self):
        super().__init__()
        self.side_panel = QWidget(self)
        self.city_label = QLabel("Enter city name to see weather:", self)
        self.city_input = QLineEdit(self)
        self.get_weather_button = QPushButton("Get Weather", self)
        self.emoji_label = QLabel("🗺️", self)
        self.temperature_label = QLabel("", self)
        self.weather_info_label = QLabel("Search a city or click\nanywhere on the map.", self)
        self.hint_label = QLabel("Hover the map for a quick look,\nclick to pin a location.", self)

        self.map_view = QWebEngineView(self)
        self.bridge = Bridge()
        self.channel = QWebChannel(self.map_view.page())
        self.initUI()

    def initUI(self):
        self.setWindowTitle("Weather App")
        self.setGeometry(100, 100, 1100, 700)

        vbox = QVBoxLayout(self.side_panel)
        vbox.addWidget(self.city_label)
        vbox.addWidget(self.city_input)
        vbox.addWidget(self.get_weather_button)
        vbox.addSpacing(10)
        vbox.addWidget(self.emoji_label)
        vbox.addWidget(self.temperature_label)
        vbox.addWidget(self.weather_info_label)
        vbox.addStretch(1)
        vbox.addWidget(self.hint_label)
        self.side_panel.setFixedWidth(300)

        hbox = QHBoxLayout()
        hbox.setContentsMargins(0, 0, 0, 0)
        hbox.setSpacing(0)
        hbox.addWidget(self.side_panel)
        hbox.addWidget(self.map_view, 1)
        self.setLayout(hbox)

        for label in (self.city_label, self.emoji_label, self.temperature_label,
                      self.weather_info_label, self.hint_label):
            label.setAlignment(Qt.AlignCenter)
        self.city_input.setAlignment(Qt.AlignCenter)
        self.weather_info_label.setWordWrap(True)

        self.city_label.setObjectName("city_label")
        self.city_input.setObjectName("city_input")
        self.city_input.setPlaceholderText("e.g. Istanbul")
        self.city_input.setFocus()
        self.get_weather_button.setObjectName("get_weather_button")
        self.emoji_label.setObjectName("emoji_label")
        self.temperature_label.setObjectName("temperature_label")
        self.weather_info_label.setObjectName("weather_info_label")
        self.hint_label.setObjectName("hint_label")
        self.side_panel.setObjectName("side_panel")
        self.side_panel.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("main_window")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            #city_label, #weather_info_label {
                font-size: 16px;
                margin: 10px;
                color: #E5E1DA;
            }
            #city_input {
                font-size: 14px;
                padding: 5px;
                margin: 10px;
                background-color: #F1F0E8;
                border: 1px solid #619DC6;
                border-radius: 4px;
                color: #2196F3;
            }
            #get_weather_button {
                background-color: #B3B8CF;
                font-size: 14px;
                padding: 5px;
                margin: 10px;
                border: none;
                border-radius: 4px;
            }
            #get_weather_button:hover {
                background-color: #A6C8E2;
            }
            #emoji_label {
                font-size: 64px;
            }
            #temperature_label {
                font-size: 48px;
                font-weight: bold;
                color: #E5E1DA;
            }
            #hint_label {
                font-size: 12px;
                margin: 10px;
                color: #E5E1DA;
            }
            #side_panel {
                background-color: #89A8B2;
                border-right: 2px solid #A6C8E2;
            }
            #main_window {
                background-color: #89A8B2;
            }
        """)

        # Map: Leaflet + CARTO tiles, talking to Python through the web channel.
        self.channel.registerObject("bridge", self.bridge)
        self.map_view.page().setWebChannel(self.channel)
        self.map_view.setContextMenuPolicy(Qt.NoContextMenu)   # right-click removes pins
        html = (MAP_HTML
                .replace("__CARTO_API_KEY__", CARTO_API_KEY)
                .replace("__QWEBCHANNEL_JS__", load_qwebchannel_js()))
        self.map_view.setHtml(html, QUrl("https://weather-map.local/"))

        self.bridge.panelWeather.connect(self.on_panel_weather)
        self.bridge.searchFailed.connect(self.display_error)
        self.get_weather_button.clicked.connect(self.get_weather)
        self.city_input.returnPressed.connect(self.get_weather)

    def get_weather(self):
        city = self.city_input.text().strip()
        if not city:
            self.display_error("Please enter a city name.")
            return
        self.display_message("Searching…")
        self.bridge.search_place(city)

    def on_panel_weather(self, raw):
        weather_data = json.loads(raw)
        if "error" in weather_data:
            self.display_error(weather_data["error"])
        else:
            self.display_weather(weather_data)

    def display_message(self, message, emoji=""):
        self.weather_info_label.setStyleSheet("")
        self.emoji_label.setText(emoji)
        self.temperature_label.setText("")
        self.weather_info_label.setText(message)

    def display_error(self, message):
        self.display_message(message, "⚠️")
        self.weather_info_label.setStyleSheet("font-size: 14px; color: #C0392B;")

    def display_weather(self, weather_data):
        self.weather_info_label.setStyleSheet("")
        if weather_data["name"]:
            place = weather_data["name"]
            if weather_data["country"]:
                place += f", {weather_data['country']}"
        else:
            place = f"{weather_data['lat']:.2f}°, {weather_data['lon']:.2f}°"

        icon = weather_data["icon"]
        emoji = "🌙" if icon == "01n" else WEATHER_EMOJI.get(icon[:2], "🌡️")
        self.emoji_label.setText(emoji)
        self.temperature_label.setText(f"{round(weather_data['temp'])}°C")
        self.weather_info_label.setText(
            f"{place}\n"
            f"{weather_data['description'].capitalize()}\n\n"
            f"Feels like {round(weather_data['feels_like'])}°C\n"
            f"Humidity {weather_data['humidity']}%\n"
            f"Wind {weather_data['wind']} m/s"
        )


if __name__ == "__main__":
    app = QApplication(sys.argv)
    weather_app = WeatherApp()
    weather_app.show()
    sys.exit(app.exec_())
