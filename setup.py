#!/usr/bin/env python3
"""
Setup script for the PostgreSQL Query CLI.
"""

from setuptools import setup, find_packages
from pathlib import Path

# Read the README file
this_directory = Path(__file__).parent
try:
    long_description = (this_directory / "README.md").read_text(encoding="utf-8")
except FileNotFoundError:
    long_description = "A powerful CLI for querying PostgreSQL databases with advanced filtering and JSON export capabilities"

# Requirements
requirements = [
    "psycopg2-binary>=2.9.0",
    "tabulate>=0.9.0",
]

setup(
    name="fundamental-ocean",
    version="1.0.0",
    description="A powerful CLI for querying PostgreSQL databases with advanced filtering and JSON export capabilities",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Altera",
    author_email="hello@altera.ai",
    url="https://github.com/altera-ai/fundamental-ocean",
    packages=find_packages(),
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "ocean=fundamental_ocean.ocean.cli.main:main",
            "fundamental-ocean=fundamental_ocean.ocean.cli.main:main",
        ],
    },
    python_requires=">=3.8",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Database",
        "Topic :: Database :: Database Engines/Servers",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: System :: Systems Administration",
        "Topic :: Utilities",
    ],
    keywords="postgresql postgres database cli query json export sql",
    project_urls={
        "Bug Reports": "https://github.com/altera-ai/fundamental-ocean/issues",
        "Source": "https://github.com/altera-ai/fundamental-ocean",
        "Documentation": "https://github.com/altera-ai/fundamental-ocean#readme",
    },
    include_package_data=True,
)
