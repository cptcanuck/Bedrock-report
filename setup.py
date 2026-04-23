from setuptools import setup, find_packages

setup(
    name="bedrock-audit",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "boto3>=1.34.0",
        "botocore>=1.34.0",
        "click>=8.1.0",
        "jinja2>=3.1.4",
    ],
    entry_points={
        "console_scripts": [
            "bedrock-audit=bedrock_audit.cli:main",
        ],
    },
    python_requires=">=3.10",
)
