# WeatherApp

PyQt5 ile yazılmış masaüstü hava durumu uygulaması. Şehir arar, OpenWeatherMap'ten anlık hava durumunu getirir ve Carto harita altlığı üzerinde gösterir.

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## API anahtarlar

İki anahtar gerekir:

- [OpenWeatherMap](https://openweathermap.org/api) API anahtarı
- [Carto](https://carto.com/) harita anahtarı

Anahtarları ortam değişkeni olarak tanımlayın (`.env.example` dosyasına bakın):

```bash
export OPENWEATHER_API_KEY="..."
export CARTO_API_KEY="..."
```

## Çalıştırma

```bash
python3 main.py
```
