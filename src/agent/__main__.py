"""Local-only web server entry point."""

import argparse

import uvicorn


def main():
    parser = argparse.ArgumentParser(description="HaoCode 本地开发工作台")
    parser.add_argument("--port", type=int, default=8000, help="监听端口")
    args = parser.parse_args()
    uvicorn.run("agent.server:app", host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
