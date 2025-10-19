from multicut.webenv.server.spreadjs_env_app import app, disable_headless

disable_headless()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
