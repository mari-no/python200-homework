
### Week 11 Warmup

from prefect import task, get_run_logger


### Prefect Question 1

# A @task is an individual step in a workflow.
# A @flow organizes and runs multiple tasks in the correct order.
# I would not use @task for a simple Celsius to Fahrenheit conversion
# because it is just an in-memory calculation without I/O.
# A regular Python function is enough for this.


### Prefect Question 2

@task(retries=3, retry_delay_seconds=30)


### Prefect Question 3

# I would open the failed flow run in the Prefect UI and select
# the transform task.
# I would check its logs and error details to find the exception,
# error message, and traceback.
# I would also check which step caused the failure.
# Since transform failed, load_enriched would not run.


### Production Question 1

# raise_for_status() checks the HTTP response status code.
# If the API returns an error (4xx or 5xx), it raises an exception.
# This is better than printing an error because the task stops
# and Prefect can recognize the failure and retry it if configured.
# If we only print an error, the task can continue running,
# and downstream tasks might execute with invalid or missing data.


### Production Question 2

# Upsert inserts a new record or updates an existing record
# if a record with the same date already exists.
# This prevents duplicate records when we run the pipeline again.
# If we used insert instead, the pipeline could fail because
# records with the same dates already exist in the database.


### Production Question 3

@task
def log_enrichment_count(enrichment_records: list):
    logger = get_run_logger()
    logger.info(f"Upserted {len(enrichment_records)} enrichment records.")


### Production Question 4

# The incremental processing check makes sure we process only
# records that have not been enriched yet.
# This avoids running the ML model and LLM on the same records again.
# Without this check, all 365 records would be processed every time.
# This would increase API costs, make the pipeline slower,
# and could overwrite existing enrichment results unnecessarily.
