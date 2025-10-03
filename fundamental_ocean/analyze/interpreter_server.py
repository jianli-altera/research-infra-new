import asyncio
import base64
import io
import json
import signal
import traceback
from contextlib import redirect_stderr, redirect_stdout

import cloudpickle
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()
execution_globals = {}
DEFAULT_PORT = 8000


def timeout_handler(signum, frame):
    raise TimeoutError("Code execution timed out")


signal.signal(signal.SIGALRM, timeout_handler)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.post("/init")
async def init(request: Request):
    global execution_globals
    data = await request.json()
    command = data.get("command", "")
    try:
        if command.get("globals"):
            globals_data = base64.b64decode(command["globals"])
            execution_globals = cloudpickle.loads(globals_data)
        else:
            execution_globals = {}
        print(json.dumps({"status": "initialized"}), flush=True)
        return JSONResponse({"status": "initialized"})
    except Exception as e:
        print(json.dumps({"error": f"Initialization failed: {e}"}), flush=True)
        return JSONResponse({"error": f"Initialization failed: {e}"})


@app.post("/exec")
async def exec_code(request: Request):
    """
    Execute Python code sent in the request body as JSON: {"code": "<python_code>"}
    Returns the stdout, stderr, and any exception traceback.
    """
    data = await request.json()
    code = data.get("code", "")

    stdout_io = io.StringIO()
    stderr_io = io.StringIO()
    result = None
    exc_trace = None
    exception_error = None

    timeout = float(data.get("timeout", -1))

    if timeout > 0:
        signal.setitimer(signal.ITIMER_REAL, timeout)

    with redirect_stdout(stdout_io), redirect_stderr(stderr_io):
        try:
            await asyncio.to_thread(exec, code, execution_globals)
        except TimeoutError as e:
            exception_error = f"Timeout Error: {e}"
        except Exception:
            exc_trace = traceback.format_exc()
            exception_error = f"Execution Error: {exc_trace}"
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)

    # Response includes:
    # - stdout: Regular output from print(), etc.
    # - stderr: Error stream output (warnings, debug info only)
    # - error: Python exception messages (if any occurred)
    response = {
        "stdout": stdout_io.getvalue(),
        "stderr": stderr_io.getvalue(),
        "result": result,
        "exception": exc_trace,
    }

    if exception_error:
        response["error"] = exception_error

    return JSONResponse(response)


@app.get("/health")
async def health():
    return JSONResponse({"status": "healthy"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=DEFAULT_PORT)
