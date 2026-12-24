# Dockerfile - the recipe for our Airflow "box" (image).
# Start from the official Airflow image, then add our own pipeline tools next to it.

# 1) Official Airflow 3.4.1 image with Python 3.12 (Airflow and its web UI are already inside)
FROM apache/airflow:3.4.1-python3.12

# 2) Copy the list of packages our pipeline needs (requirements.txt from the repo root)
COPY requirements.txt /tmp/requirements.txt

# 3) Make a SEPARATE Python environment for our code + dbt, so their packages
#    can never clash with Airflow's own packages. Same dbt versions as on the laptop.
RUN python -m venv /home/airflow/pipeline \
 && /home/airflow/pipeline/bin/pip install --no-cache-dir -r /tmp/requirements.txt \
        "dbt-core==1.12.8" "dbt-snowflake==1.12.6"