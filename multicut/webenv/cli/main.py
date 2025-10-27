from multicut.webenv.server.spreadjs_env_app import app, disable_headless


def main():
    """Entry point for the spreadjs-server CLI command"""
    import uvicorn

    disable_headless()
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
