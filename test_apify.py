from dotenv import load_dotenv
load_dotenv()

from data.weather import fetch_weather_apify, TARGET_CITIES

print("Testing Apify weather fetch...")
results = fetch_weather_apify(TARGET_CITIES)

for city, records in results.items():
    if records:
        r = records[0]
        print(f"  {city}: high={r.get('high_f') or r.get('temperature')} source={r.get('source','apify')}")
    else:
        print(f"  {city}: NO DATA")

print("Done.")
