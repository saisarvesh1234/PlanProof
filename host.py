"""Single-host Streamlit service. Always require OIDC, including behind a proxy."""

import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
os.environ["PLANPROOF_MODE"] = "hosted"
os.execv(
    sys.executable,
    [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "app.py",
        "--server.address=127.0.0.1",
        "--server.port=8501",
        "--server.headless=true",
        "--server.fileWatcherType=none",
        "--server.enableXsrfProtection=true",
        "--server.enableCORS=true",
        "--server.enableAgentApi=false",
        "--client.showErrorDetails=none",
        "--client.toolbarMode=minimal",
    ],
)
