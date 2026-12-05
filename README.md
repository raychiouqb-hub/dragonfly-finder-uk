# Dragonfly Finder UK
Requires Python 3.10+ and internet. On Mac, open Terminal in this folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local URL printed in Terminal (usually http://localhost:8501). Stop with Ctrl+C.
Search a species, confirm the taxon, set filters and click Find photography sites. Expand sites to review photos and open Google Maps. Search uses public iNaturalist API and Nominatim geocoding; no key needed. Unknown GPS accuracy and obscured records are excluded. Research Grade is not expert verification. Scores are heuristic; no access or breeding verification. The record cap can bias seasonal results toward recent years. UK place filter uses iNaturalist place 6857; live API compatibility has not been tested in the offline build environment. Map tiles require internet. Starting location is sent to Nominatim and coordinates to iNaturalist. No accounts or persistent storage required.
