import json
import os
import time

import requests

for metric in (
    "container_memory_working_set_bytes",
    "container_cpu_usage_seconds_total",
    "db_busy",
):
    for job in ["api"] if metric == "db_busy" else ["pg", "my", "api", "load"]:
        identity = os.getenv(job.upper())
        query = metric if metric == "db_busy" else metric + '{id="/docker/' + identity + '"}'
        end = time.time()
        resp = requests.get(
            "http://prom:9090/api/v1/query_range",
            params=dict(query=query, start=end - 10800, end=end, step=2),
        ).json()
        data = resp["data"]["result"]
        print(job, metric, len(data))
        json.dump(data, open("out/" + job + "_" + metric + ".metrics", "w"))
