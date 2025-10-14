# Cutlet - Excel Automation Agent

Cutlet is a VM-resident agent that manages Excel automation sessions. It follows a Kubernetes-inspired architecture with modular components for resource management, session handling, and code updates.

## Quick Start: Using uv (recommended)

1. Start `multicut` server locally in one terminal

```bash
aws sso login # you don't necessarily need it
uv run -m multicut.servers.cli.main
```

2. Start the `cutlet` in another terminal

```bash
# From the cutlet directory
cd multicut/cutlet

# install in development mode
uv pip install -e .

# Run directly with uv
cutlet --api-server-url http://0.0.0.0:8000
```

## Developement/Test Excel Actor Only

```bash
cd multicut/cutlet
uv run test/test_single_actor.py
```

## Question: why this `src/cutlet` code structure?

The cutlet tool is intended to be independently packaged, build, and shipped to any windows VM and I (Feitong Yang) wanted not to import anything outside this directory, and hold a relative independency. That's why, you would see the import is `from cutlet.libs.version import __version__`, instead of `from multicut.cutlet.libs.version import __version__`. Due to my intention of the import path, it turns out I cannot figure out how to have a flat code structure. After a few iteration with GPT and Claude, I ended up with following another conventional python package structure: `src/cutlet` to easy the independency.

Maybe there is a way to configure the `pyproject.toml` with a flat code structure while maintaining the independence of the `cutlet`. However, that would be another time. Your refactorization is warmly welcomed, my dear reader of this README!

## Version Bump for `cutlet`

```bash
cd multicut/cutlet
# this needs uv 0.9.0+
uv version --bump patch
```