# WeatherApp

PyQt5 ile yazilmis masaustu hava durumu uygulamasi. Sehir arar, OpenWeatherMap'ten anlik hava durumunu getirir ve Carto harita altligi uzerinde gosterir.

## Kurulum

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## API anahtarlari

Iki anahtar gerekir:

- [OpenWeatherMap](https://openweathermap.org/api) API anahtari
- [Carto](https://carto.com/) harita anahtari

Anahtarlari ortam degiskeni olarak tanimlayin (`.env.example` dosyasina bakin):

```bash
export OPENWEATHER_API_KEY="..."
export CARTO_API_KEY="..."
```

## Calistirma

```bash
python3 main.py
```
