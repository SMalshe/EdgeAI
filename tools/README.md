# tools

`refresh_catalog.py` updates `webui/model_catalog.json`, the model descriptions
shown in the app. Run it by hand when the list of models changes. It is the only
script here, and it needs a network connection.

```bash
python3 tools/refresh_catalog.py
```
