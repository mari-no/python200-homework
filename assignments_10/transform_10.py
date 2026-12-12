##Video link: https://youtu.be/-GsAS2XPsvA
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
from supabase import create_client
from prefect import flow, task

from weather_model import WeatherClassifier


##### Configuration

BASE_DIR = Path(__file__).parent
PROJECT_DIR = BASE_DIR.parent

ENV_PATH = PROJECT_DIR / "assignments_09" / ".env"

load_dotenv(ENV_PATH, override=True)

MODEL_PATH = BASE_DIR / "models" / "weather_classifier.pkl"

OPENAI_MODEL = "gpt-4o-mini"

FALLBACK_SUMMARY = (
    "Weather recommendation unavailable due to an API error."
)


##### Initialize clients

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


##### Step 1: Incremental Read

@task
def fetch_unprocessed_records():
    supabase = get_supabase_client()

    # Fetch all raw weather records
    raw_response = (
        supabase.table("weather_raw")
        .select("*")
        .execute()
    )

    # Fetch dates that are already enriched
    enriched_response = (
        supabase.table("weather_enriched")
        .select("date")
        .execute()
    )

    raw_records = raw_response.data

    enriched_dates = {
        record["date"]
        for record in enriched_response.data
    }

    # Find records that have not been processed yet
    unprocessed = [
        record
        for record in raw_records
        if record["date"] not in enriched_dates
    ]

    # Print a summary
    print("\n--- Incremental Read ---")
    print(f"Raw records: {len(raw_records)}")
    print(f"Already enriched: {len(enriched_dates)}")
    print(f"To process: {len(unprocessed)}")

    return raw_records, unprocessed


##### Step 2: ML Transform

@task
def run_ml_transform(records):
    if not records:
        return []

    # Load the trained weather classifier
    classifier = WeatherClassifier(str(MODEL_PATH))

    # Run the ML classifier on unprocessed records
    predictions = classifier.predict(records)

    enrichment_records = []

    # Build enrichment records using ML predictions
    for record, prediction in zip(records, predictions):
        enrichment_records.append({
            "date": record["date"],
            "good_for_running": prediction.label == "good",
            "confidence": prediction.probability
        })

    # Count days classified as good for running
    good_days = sum(
        record["good_for_running"]
        for record in enrichment_records
    )

    # Get confidence values
    confidence_values = [
        record["confidence"]
        for record in enrichment_records
    ]

    # Print prediction summary
    print("\n--- ML Transform ---")
    print(f"Days classified as good: {good_days}")

    if confidence_values:
        print(
            f"Confidence range: "
            f"{min(confidence_values):.4f} - "
            f"{max(confidence_values):.4f}"
        )

    return enrichment_records


##### Step 3: LLM Transform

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


@task
def run_llm_transform(records, raw_records):
    if not records:
        return records

    client = get_openai_client()

    # Create a dictionary to find weather data by date
    weather_by_date = {
        record["date"]: record
        for record in raw_records
    }

    print("\n--- LLM Transform ---")

    # Generate an LLM summary for each enrichment record
    for index, enrichment in enumerate(records, start=1):
        weather = weather_by_date[enrichment["date"]]

        try:
            # Send weather data and ML prediction to OpenAI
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

            # Extract the generated summary
            summary = response.choices[0].message.content

            enrichment["llm_summary"] = (
                summary.strip()
                if summary
                else FALLBACK_SUMMARY
            )

        except Exception as error:
            # Use a fallback summary if the API request fails
            print(
                f"API error for {enrichment['date']}: {error}"
            )
            enrichment["llm_summary"] = FALLBACK_SUMMARY

        # Print progress every 50 records
        if index % 50 == 0:
            print(f"Processed {index}/{len(records)} records")

    print(f"LLM enrichment completed: {len(records)} records")

    return records


##### Step 4: Load

@task
def load_enriched_records(records):
    supabase = get_supabase_client()

    if not records:
        print("\nNo new records to upsert.")
        return 0

    # Save enrichment records to Supabase
    response = (
        supabase.table("weather_enriched")
        .upsert(records, on_conflict="date")
        .execute()
    )

    rows_upserted = len(response.data)

    print("\n--- Load ---")
    print(f"Rows upserted: {rows_upserted}")

    return rows_upserted


##### Step 5: Verify
# Strong example: "Today is suitable for outdoor running due to the mild
# temperatures, no precipitation, and manageable wind speed..."
# This is a good summary because it considers multiple weather factors
# and clearly explains why the conditions are suitable for running.

# Weaker example: "Running is not recommended today due to the high
# maximum wind speed of 28.0 km/h..."
# This summary focuses only on wind speed and ignores other weather
# conditions, such as temperature and precipitation.
# This might be caused by the prompt not explicitly requiring the LLM
# to consider all available weather features when making its recommendation.
def verify_results(supabase):
    # Fetch all enriched records from Supabase
    response = (
        supabase.table("weather_enriched")
        .select("*")
        .execute()
    )

    records = response.data

    # Count days classified as good for running
    good_days = sum(
        record["good_for_running"]
        for record in records
    )

    print("\n--- Verification ---")
    print(f"Total enriched rows: {len(records)}")
    print(f"Good running days: {good_days}")

    # Display five sample records
    print("\nFive sample records:")

    for record in records[:5]:
        print({
            "date": record["date"],
            "good_for_running": record["good_for_running"],
            "confidence": record["confidence"],
            "llm_summary": record["llm_summary"]
        })


##### Step 7: Prefect Flow

@flow(log_prints=True)
def weather_enrichment_flow():

    # Step 1: Find records that need processing
    raw_records, unprocessed_records = fetch_unprocessed_records()

    if unprocessed_records:
        # Step 2: Run ML predictions
        enrichment_records = run_ml_transform(unprocessed_records)

        # Step 3: Generate LLM summaries
        enrichment_records = run_llm_transform(
            enrichment_records,
            raw_records
        )

        # Step 4: Save enriched records to Supabase
        load_enriched_records(enrichment_records)

    else:
        print("\nEverything is already enriched!")

    # Step 5: Verify the results
    verify_results(get_supabase_client())


##### Step 8: Reflection

# My ML classifier was trained using Austin weather data, and my
# Week 9 dataset was also from Austin. Because the training and
# prediction data come from the same city, I expect the predictions
# to be reasonably accurate. However, weather patterns can change,
# so the model may not always predict correctly.
#
# The LLM does not override the ML classifier. It uses the model's
# prediction and weather features to generate an explanation.
# This means the LLM adds a human-readable recommendation, but the
# original classification and confidence remain unchanged.
# One limitation is that the generated explanation could still be
# misleading or inconsistent with the prediction.
#
# If I processed 50,000 records, my main concerns would be cost
# and latency because the pipeline currently makes one LLM API
# request for each record. I would consider batching requests,
# processing them asynchronously, and avoiding unnecessary API
# calls. This could make the pipeline faster and less expensive.


##### Main

if __name__ == "__main__":
    weather_enrichment_flow()
