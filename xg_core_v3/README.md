# xg_core_v3 — the live xG model

**Vendored copy** of XLALIGA's `xg_core_v3/`, file-synced. This is the xG engine
LIGYONERIM actually scores with: 23 features, LR + monotone-GBM + market-distill
blend behind an isotonic calibration map, trained on La Liga + EPL (four seasons
each) plus the World Cup, ~77k shots.

Five of its features are read off the **assisting pass**, so a shot cannot be scored
from coordinates alone. Score a whole match at once and read results back per shot:

```python
from legion.xg_model import match_xg_by_event
xg_by_event = match_xg_by_event(match_data)   # id(event) -> calibrated xG
```

Keyed on `id(event)` deliberately — WhoScored's `eventId` is not unique within a
match, and a dict keyed on it silently drops or mis-assigns shots.

Retrain in XLALIGA and copy the folder here; never edit the artifact in place.
