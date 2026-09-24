# Permission watchdog

The watchdog is a separate, read-only OPC UA monitoring process. It sends an email after all
configured permissions were active and any permission is subsequently lost. Repeated inactive
readings produce no further alert until all permissions recover. Connection/read errors are logged
and retried with the existing polling interval; they do not themselves produce permission-loss emails.

Copy `live_experiment_watchdog.toml.example` to an ignored local `.toml` file and configure the endpoint,
nonempty `watchdog.permission_node_ids` list, and SMTP settings. Credentials belong only in the local file.
Start a configured deployment with:

```bash
poetry run python -m eta_factory_thermal_system_operation.utils.live_utils.live_experiment_watchdog --config /path/to/watchdog.toml
```

HNHT supplies its original two permission nodes in
`eta_hnht_only/monitoring/live_experiment_watchdog.toml.example`. Copy that example to
`live_experiment_watchdog.toml` in the same directory and configure credentials before using:

```bash
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.monitoring.live_experiment_watchdog
```

An existing local configuration from `common/` must be migrated explicitly: add the permission-node
list from the HNHT example and pass its path with `--config`, or place it beside the HNHT entry point.
Local configuration files and credentials are not moved automatically.
