import uvicorn

from multicut.agent_proxy.proxy_app import web_app

if __name__ == "__main__":
    uvicorn.run(web_app, host="0.0.0.0", port=8080)
