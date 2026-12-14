#!/usr/bin/env python3
import sys
from src.application import RytmografApplication

if __name__ == "__main__":
    app = RytmografApplication()
    sys.exit(app.run(sys.argv))

