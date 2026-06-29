"""python -m agent entry point - starts FastAPI server."""

import sys
import os

# Add src to path for direct execution
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    import uvicorn
    uvicorn.run(
        "agent.server:app",
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
