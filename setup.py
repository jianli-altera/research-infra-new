#!/usr/bin/env python3
"""
Setup script for the database query CLI.
"""

from setuptools import setup, find_packages

with open("requirements.txt", "r") as f:
    requirements = [
        line.strip() for line in f if line.strip() and not line.startswith("#")
    ]

setup(
    name="datalake-cli",
    version="1.0.0",
    description="CLI for querying shortcut benchmark database",
    author="Altera",
    packages=find_packages(),
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "datalake-query=cli.main:main",
        ],
    },
    python_requires=">=3.8",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
)
