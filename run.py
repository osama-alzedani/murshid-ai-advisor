"""Start Murshid:  python run.py   (then open http://127.0.0.1:5000)

Offline mode works with only Flask, pandas and matplotlib installed.
For the LLM agent: pip install -r requirements-llm.txt and set MURSHID_MODEL.
"""
from murshid.env import load_env, utf8_console

if __name__ == "__main__":
    utf8_console()
    load_env()
    from murshid.core.db import ensure_db
    ensure_db()
    from murshid.web.app import main
    main()
