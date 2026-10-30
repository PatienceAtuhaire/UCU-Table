"""webapp.py : START THE WEB INTERFACE

Run:   python webapp.py            then open  http://127.0.0.1:5050
       (or use run_web.bat / bash run_web.sh)

Log in with  manager / 1234  or  cashier / 0000.

Options (set as environment variables before running):
    PORT=8000            use another port
    HOST=0.0.0.0         let OTHER devices on your Wi-Fi open the site, e.g. to
                         test on your phone at http://<this-computer's-IP>:5050
                         (only do this on a network you trust: it is a
                         learning server, not a production one)
    FOOD_DEBUG=1         debug mode: auto-reload on code changes and detailed
                         error pages. NEVER use debug mode on a public server.
    FOOD_SECRET_KEY=...  keep logins valid across restarts

The console app (python main.py) still works and shares the SAME food.db.
"""
import os

from web import create_app

flask_app = create_app()

if __name__ == "__main__":
    flask_app.run(host=os.environ.get("HOST", "127.0.0.1"),
                  port=int(os.environ.get("PORT", "5050")),
                  debug=os.environ.get("FOOD_DEBUG") == "1")
