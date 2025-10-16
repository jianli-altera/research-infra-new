import argparse
import json

import requests

MODAL_BASE_URL = (
    "https://shortcut-staging--shortcut-runner-shortcut-runner-api.modal.run"
)


def grab_trace(run_id: str, task_id: str | None = None) -> list:
    """Grab trace from run_id and task_id"""
    url = f"{MODAL_BASE_URL}/runs/{run_id}"
    response = requests.get(url).json()
    runs = [
        t for t in response["tasks"] if t["task_id"].split("_run")[0] == task_id
    ]  # may be multiple trials

    output = []
    for run in runs:
        result_json_path = run["result_json_path"]

        json_file = requests.get(
            f"{MODAL_BASE_URL}/files{result_json_path.replace('/data/', '/')}"
        )
        output.append(json.loads(json_file.content))
    return output


if __name__ == "__main__":
    # parse args for run and task id
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "run_id",
        help="ID of the benchmark run to verify",
        default="benchmark_20250926_230041_c0a61169",
    )
    parser.add_argument("task_id", help="ID of the task to verify", default="say_hi")
    args = parser.parse_args()

    # grab trace from run_id and task_id
    trace = grab_trace(args.run_id, args.task_id)
    print(trace)
