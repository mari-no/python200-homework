## Link to the video: https://youtu.be/zrs7bxABL5g
import os
from pathlib import Path

import requests
from dotenv import load_dotenv
from openai import OpenAI
from supabase import create_client
from prefect import flow, task

from weather_model import WeatherClassifier


### Configuration

BASE_DIR = Path(__file__).parent
PROJECT_DIR = BASE_DIR.parent

ENV_PATH = PROJECT_DIR / "assignments_09" / ".env"
MODEL_PATH = BASE_DIR / "models" / "weather_classifier.pkl"

load_dotenv(ENV_PATH, override=True)

OPENAI_MODEL = "gpt-4o-mini"

FALLBACK_SUMMARY = (
    "Weather recommendation unavailable due to an API error."
)

LATITUDE = 30.2672
LONGITUDE = -97.7431

START_DATE = "2023-01-01"
END_DATE = "2023-12-31"


### Initialize clients

def get_supabase_client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")

    if not supabase_url or not supabase_key:
        raise ValueError("Missing Supabase environment variables.")

    return create_client(
        supabase_url.strip(),
        supabase_key.strip()
    )


def get_openai_client():
    api_key = os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise ValueError("Missing OPENAI_API_KEY.")

    return OpenAI(api_key=api_key)


### Extract task

@task(retries=2, retry_delay_seconds=10)
def extract():

    url = "https://archive-api.open-meteo.com/v1/archive"

    params = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "daily": [
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "wind_speed_10m_max"
        ],
        "timezone": "America/Chicago"
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    daily_data = response.json()["daily"]

    records = []

    for index, date in enumerate(daily_data["time"]):
        records.append({
            "date": date,
            "temperature_2m_max": daily_data["temperature_2m_max"][index],
            "temperature_2m_min": daily_data["temperature_2m_min"][index],
            "precipitation_sum": daily_data["precipitation_sum"][index],
            "wind_speed_10m_max": daily_data["wind_speed_10m_max"][index]
        })

    print(f"Extracted {len(records)} weather records.")

    return records


### Load raw task

@task(retries=2, retry_delay_seconds=5)
def load_raw(records):

    supabase = get_supabase_client()

    response = (
        supabase.table("weather_raw")
        .upsert(records, on_conflict="date")
        .execute()
    )

    rows_upserted = len(response.data or [])

    print(f"Upserted {rows_upserted} records into weather_raw.")


### LLM configuration

SYSTEM_PROMPT = """
You are a helpful weather assistant.

Your task is to provide a one-sentence recommendation
about whether a day is suitable for outdoor running.

Use the supplied weather features and ML prediction.

Consider:
- Maximum and minimum temperature
- Precipitation
- Maximum wind speed
- The ML model's prediction

Be concise and practical.

If the model predicts good, explain why the conditions
are favorable.

If the model predicts skip, explain what weather
conditions might make running less comfortable.

Do not invent weather conditions or contradict the
provided data.

Return exactly one sentence.
"""


### Create user message

def create_user_message(weather, prediction):
    return f"""
Date: {weather['date']}

Weather features:
- Maximum temperature: {weather['temperature_2m_max']} °C
- Minimum temperature: {weather['temperature_2m_min']} °C
- Precipitation: {weather['precipitation_sum']} mm
- Maximum wind speed: {weather['wind_speed_10m_max']} km/h

ML prediction: {
    'Good for running' if prediction['good_for_running']
    else 'Not recommended for running'
}

ML confidence: {prediction['confidence']:.4f}

Provide one sentence explaining the recommendation.
"""


### Transform task

@task
def transform():

    supabase = get_supabase_client()

    ### Fetch raw weather records

    raw_response = (
        supabase.table("weather_raw")
        .select("*")
        .execute()
    )

    raw_records = raw_response.data or []

    ### Fetch already enriched dates

    enriched_response = (
        supabase.table("weather_enriched")
        .select("date")
        .execute()
    )

    enriched_dates = {
        record["date"]
        for record in (enriched_response.data or [])
    }

    ### Find unprocessed records

    unprocessed = [
        record
        for record in raw_records
        if record["date"] not in enriched_dates
    ]

    print("\n--- Incremental Read ---")
    print(f"Raw records: {len(raw_records)}")
    print(f"Already enriched: {len(enriched_dates)}")
    print(f"To process: {len(unprocessed)}")

    if not unprocessed:
        print("Everything is already enriched!")
        return []

    ### Run ML classifier

    classifier = WeatherClassifier(str(MODEL_PATH))

    predictions = classifier.predict(unprocessed)

    enrichment_records = []

    for record, prediction in zip(unprocessed, predictions):
        enrichment_records.append({
            "date": record["date"],
            "good_for_running": prediction.label == "good",
            "confidence": prediction.probability
        })

    ### Run LLM enrichment

    client = get_openai_client()

    print("\n--- LLM Transform ---")

    for index, enrichment in enumerate(enrichment_records, start=1):

        weather = unprocessed[index - 1]

        try:
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": SYSTEM_PROMPT
                    },
                    {
                        "role": "user",
                        "content": create_user_message(
                            weather,
                            enrichment
                        )
                    }
                ],
                temperature=0.3,
                max_tokens=100
            )

            summary = response.choices[0].message.content

            enrichment["llm_summary"] = (
                summary.strip()
                if summary
                else FALLBACK_SUMMARY
            )

        except Exception as error:
            print(
                f"API error for {enrichment['date']}: {error}"
            )
            enrichment["llm_summary"] = FALLBACK_SUMMARY

        ### Print progress

        if index % 50 == 0 or index == len(enrichment_records):
            print(
                f"Processed {index}/{len(enrichment_records)} records"
            )

    print(
        f"LLM enrichment completed: {len(enrichment_records)} records"
    )

    return enrichment_records


### Load enriched task

@task(retries=2, retry_delay_seconds=5)
def load_enriched(records):

    if not records:
        print("\nNo new records to upsert.")
        return

    supabase = get_supabase_client()

    response = (
        supabase.table("weather_enriched")
        .upsert(records, on_conflict="date")
        .execute()
    )

    rows_upserted = len(response.data or [])

    print("\n--- Load Enriched ---")
    print(f"Upserted {rows_upserted} records into weather_enriched.")


### Prefect flow

@flow(log_prints=True)
def weather_etl_flow():

    print("\nStarting Weather ETL Pipeline")

    ### Step 1: Extract

    raw_records = extract()

    ### Step 2: Load raw data

    load_raw(raw_records)

    ### Step 3: Transform

    enrichment_records = transform()

    ### Step 4: Load enriched data

    load_enriched(enrichment_records)

    print("\nWeather ETL Pipeline completed successfully!")


### Main

if __name__ == "__main__":
    weather_etl_flow()
