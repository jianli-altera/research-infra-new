# What is this CLI about.

The multicut server has a few components: api server, scheduler, etc. Their library code and unit tests are grouped in their own packages, but the server `main` run is put here, so people can come to a single place and launch all the servers, both locally and in [Modal](https://modal.com/)

## Components

**modal_deployment.py**: this is to deploy the FastAPI server to Modal.
**main.py**: this is a main entrypoint to run FastAPI server with python/uv, and can be packaged into a Docker image for serving later.
