## Part 1: Warmup

## ML/LLM Question 1
# The ML classifier produces a binary prediction (good or skip) based on
# patterns learned from training data. It is designed to make consistent,
# structured predictions.
#
# The LLM produces a text recommendation using the information provided.
# It is designed to understand context and generate human-readable text.
#
# If we swapped them, the LLM might produce inconsistent classifications,
# while the ML model would not be able to generate meaningful written
# recommendations because it predicts labels or probabilities rather
# than creating natural language.

## ML/LLM Question 2
# 1. Converting a date string like "2023-07-04" to day-of-week:
#    Use deterministic code because this is a predictable calculation.
# 2. Classifying a job posting as entry-level, mid-level, or senior:
#    Use an LLM because it can understand freeform text and context.
# 3. Predicting customer churn using 15 numeric features and labeled data:
#    Use a trained ML model because it can learn patterns from historical data.
# 4. Normalizing inconsistent city names:
#    Use deterministic code because known variations can be mapped to
#    names using predefined rules or a lookup table.
# 5. Summing a column of revenue figures:
#    Use deterministic code because addition is an exact mathematical operation.


## ML/LLM Question 3

# Incremental processing means processing only new or changed records
# instead of processing the entire dataset every time.
# It is important because it saves time and reduces LLM API costs.
# If the script re-processed all 365 records every time, it would make
# unnecessary API calls and increase costs.
# It could also cause data correctness problems if existing records
# were overwritten with different predictions or recommendations.

## Prompt Design
## Prompt Question 1
SYSTEM_PROMPT = (
    "You are writing a two-sentence running recommendation for a daily weather summary app. "
    "You will receive weather conditions for a single day and a machine learning prediction "
    "about whether the day is good for running. "
    "Write exactly two sentences. "
    "The first sentence must clearly state the prediction. "
    "The second sentence must explain the reasoning using the weather conditions "
    "and the model's confidence. "
    "Be direct, practical, and specific. "
    "Do not use bullet points, headers, or phrases like 'Based on the data'."
)
# I would change the validation logic to check for exactly two sentences
# instead of one. I would also check that the first sentence states the
# prediction and the second sentence explains the reasoning.

## Prompt Question 2
import time


def call_with_retry(client, messages, max_retries=3):
    for attempt in range(max_retries):
        try:
            return client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=100
            )
        except Exception as e:
            print(f"Attempt {attempt + 1} failed: {e}")

            if attempt < max_retries - 1:
                time.sleep(2)

    return None

# In a production pipeline, I would use this function when calling an
# external API that might temporarily fail because of network issues,
# rate limits, or server errors. Retrying helps make the pipeline more
# reliable and prevents one temporary error from stopping the entire process.