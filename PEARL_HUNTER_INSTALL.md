# Pearl Hunter — shadow installation (not production acceptance)

Only the isolated pearl-hunter-v1 branch is used. No mining commands or flight-sheet changes.
Python 3 and Linux are required. From Hive Shell, once access is available:

```sh
git clone --branch pearl-hunter-v1 --single-branch https://github.com/Lepra186/solo-radar-free.git pearl-hunter
cd pearl-hunter
python3 -m unittest discover -p 'test_pearl_hunter*.py'
python3 pearl_hunter_shadow.py --once
```

For continuous public monitoring run `python3 pearl_hunter_shadow.py`.
Stop with Ctrl-C. No HiveOS token is needed for this monitor.
If the repository is private, authenticate locally; never paste credentials into chat.
Do not install as a service or enable real switching before acceptance.

Optional standalone Telegram delivery is a Python module, not enabled by default.
Use a separate bot token stored in a local file with mode 0600; do not reuse the
existing radar bot. The send function returns success/failure without logging the token.

Outstanding: second verified network source, real historical replay, verified rig
and revenue telemetry, integrated durable execution, actual HiveOS switching and
rollback acceptance. The current package is a diagnostic prototype only.
