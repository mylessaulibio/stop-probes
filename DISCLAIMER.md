# Disclaimer

stop-probes measures notional runs on your own machine. It runs real agent framework code with notional tools and a scripted offline model, then counts what the tools wrote after a stop order.

- It doesn't verify, enforce or guarantee anything about a real agent, framework or server.
- The tools only write timestamped lines to a local file. Nothing is sent anywhere.
- Numbers depend on the machine, its load, the Python version and the package versions. Treat each run as one reading, not a rating.
- A result on a notional setup says nothing on its own about how a production system behaves. Run your own checks against your own setup.
- It isn't legal, compliance or security advice.

Provided under the MIT License, as is, with no warranty.
