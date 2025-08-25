import streamlit as st
import requests
import pandas as pd
from datetime import datetime
import pytz

# La tua API key
API_KEY = "2ad6960b736e248a494663a8ede9b825"
EU_TZ = pytz.timezone("Europe/Rome")

# cache opening e min odds
if "opening_odds" not in st.session_state:
    st.session_state["opening_odds"] = pd.DataFrame()
if "min_odds" not in st.session_state:
    st.session_state["min_odds"] = pd.DataFrame()

def fetch_odds(sport_key, day):
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/?regions=eu&markets=h2h&oddsFormat=decimal&date={day}&apiKey={API_KEY}"
    r = requests.get(url)
    if r.status_code != 200:
        return pd.DataFrame()
    data = r.json()
    rows = []
    for m in data:
        commence_utc = pd.to_datetime(m["commence_time"], utc=True)
        commence_local = commence_utc.tz_convert(EU_TZ)
        home, away = m["home_team"], m["away_team"]
        league = m.get("sport_title") or sport_key
        for bk in m.get("bookmakers", []):
            market = next((mk for mk in bk.get("markets", []) if mk.get("key") == "h2h"), None)
            if not market:
                continue
            outcome_map = {o["name"]: o["price"] for o in market.get("outcomes", [])}
            row = {
                "Campionato": league,
                "Match": f"{home} vs {away}",
                "Orario (Roma)": commence_local.strftime("%Y-%m-%d %H:%M"),
                "Bookmaker": bk["title"],
                "Home": outcome_map.get(home) or outcome_map.get("Home"),
                "Draw": outcome_map.get("Draw"),
                "Away": outcome_map.get(away) or outcome_map.get("Away"),
            }
            rows.append(row)
    return pd.DataFrame(rows)

# Funzione per aggiungere freccia ai valori
def format_with_arrow(val):
    if pd.isna(val):
        return ""
    arrow = "🟢⬆️" if val > 0 else "🔴⬇️"
    return f"{val:.2f}% {arrow}"

# Layout Streamlit
st.set_page_config(page_title="Quote Profit & Value", layout="wide")
st.title("⚽ Quote partite — Profit (Drop%) & Value")

# selettore data
oggi = datetime.now(EU_TZ).date()
day = st.date_input("📅 Scegli il giorno", oggi).strftime("%Y-%m-%d")

# scelta campionati
sports = [
    "soccer_italy_serie_a", 
    "soccer_epl", 
    "soccer_spain_la_liga", 
    "soccer_germany_bundesliga", 
    "soccer_france_ligue_one"
]
sel = st.multiselect("Campionati", sports, default=["soccer_italy_serie_a","soccer_epl"])

# toggle Profit/Value
ordina_per = st.radio("Ordina la tabella per:", ["Profit (Drop%)", "Value%"])

# soglia minima drop
soglia = st.number_input("Mostra solo partite con Drop% minimo maggiore di:", min_value=0, max_value=100, value=20, step=5)

if st.button("🔄 Aggiorna ora"):
    frames = []
    for key in sel:
        df = fetch_odds(key, day)
        if not df.empty:
            frames.append(df)

    if frames:
        out = pd.concat(frames, ignore_index=True)

        # inizializza opening e min odds
        if st.session_state["opening_odds"].empty:
            st.session_state["opening_odds"] = out.copy()
            st.session_state["min_odds"] = out.copy()
        else:
            st.session_state["min_odds"] = pd.concat([st.session_state["min_odds"], out]) \
                .groupby(["Match","Bookmaker"], as_index=False)[["Home","Draw","Away"]].min()

        # lista bookmaker disponibili
        all_books = out["Bookmaker"].unique().tolist()
        chosen_books = st.multiselect("Scegli bookmaker", all_books, default=all_books[:1])

        # filtra per bookmaker selezionati
        out = out[out["Bookmaker"].isin(chosen_books)]
        opening = st.session_state["opening_odds"][st.session_state["opening_odds"]["Bookmaker"].isin(chosen_books)]
        min_odds = st.session_state["min_odds"][st.session_state["min_odds"]["Bookmaker"].isin(chosen_books)]

        merged = out.merge(opening, on=["Match","Bookmaker"], suffixes=("", "_opening"))
        merged = merged.merge(min_odds, on=["Match","Bookmaker"], suffixes=("", "_min"))

        # PROFIT = Drop% rispetto a Opening
        for col in ["Home","Draw","Away"]:
            merged[f"{col}_Drop%"] = ((merged[f"{col}_opening"] - merged[col]) / merged[f"{col}_opening"]) * 100

        # VALUE = confronto Attuale vs Minimo
        for col in ["Home","Draw","Away"]:
            merged[f"{col}_Value%"] = ((merged[col] - merged[f"{col}_min"]) / merged[f"{col}_min"]) * 100

        # filtro soglia drop
        merged["Max Drop%"] = merged[[c for c in merged.columns if "Drop%" in c]].max(axis=1)
        merged = merged[merged["Max Drop%"] >= soglia]

        # ordina
        if ordina_per.startswith("Profit"):
            merged = merged.sort_values("Max Drop%", ascending=False)
        else:
            merged["Best Value%"] = merged[[c for c in merged.columns if "Value%" in c]].max(axis=1)
            merged = merged.sort_values("Best Value%", ascending=False)

        # formatta con frecce
        for col in [c for c in merged.columns if "Drop%" in c or "Value%" in c]:
            merged[col] = merged[col].apply(format_with_arrow)

        st.dataframe(merged, use_container_width=True)
