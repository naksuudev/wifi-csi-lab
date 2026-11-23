"""Serve the built dashboard and API together, including managed preview arguments."""

import argparse
import os
import uvicorn

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")))
parser.add_argument("--host", "--hostname", default="127.0.0.1")
parser.add_argument("--strictPort", action="store_true")
args = parser.parse_args()
uvicorn.run("csilab.app:app", host=args.host, port=args.port)
