# Stronger migration scenarios

A successful `expect` is a point-in-time comparison. It is not proof that a later asynchronous save will remain intact. Critical migrations should check the new build before any new game action and reopen it again.

```json
[
  {"load":"v2"},
  {"expect_stable":{"fields":{"version":2,"coins":1},"ms":500}},
  {"restart":true},
  {"expect_stable":{"fields":{"version":2,"coins":1},"ms":500}}
]
```

This fragment follows an asserted v1 state. `expect_stable` polls until the literal fields remain equal for the requested interval (100–5000 ms). Its deadline is the configured timeout plus the stability interval. It cannot prove persistence beyond the observation window. For asynchronous saves, also expose and assert a durable completion signal from the QA adapter.

Use `--strict-migration` to require different local directories, different file manifests, and an immediate literal `version` or `build_id` after every load and restart. All declared builds must be loaded with distinct identities. This cannot independently authenticate a dishonest adapter; the IDs must be derived from actual test build state.

```bash
godot-release-guard --scenario demo/scenario-native-reopen.json --output reports/strict-native --strict-migration
```

The two official Godot demos and the consumer fixture include reopen scenarios. These complement the earlier scenarios and preserve their reproducibility.

JSON object keys may not repeat. Unknown top-level fields are rejected, except optional schema metadata. Integer-valued numbers outside the JavaScript safe integer range (±9007199254740991) must be represented as strings; the runner refuses unsafe expectations, including nested fields and integer-valued exponent notation. An unsafe number observed from the adapter is separately typed and cannot accidentally match a safe number. Store large identifiers as strings in the adapter itself, before serialization.
