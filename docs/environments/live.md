# Real-World experiments



Real-World (Live) experiments require access to the ETA Factory building automation system. To run a live experiment in automatic mode without setting actions in the real system, use:

```shell
poetry run python -m eta_factory_thermal_system_operation.eta_hnht_only.experiments.automatic.live
```

Before a live experiment is initialized, the command displays a warning and
requires the case-sensitive confirmation phrase `LIVE`. Any other input, or a
non-interactive launch without console input, aborts before a live environment
can be initialized. This confirmation is an accident safeguard, not an
authentication mechanism. It must only be given when real-system access and
all operational safety conditions are available.

New live experiment entry points must use the scoped
`utils.live_utils.live_safety.live_system_confirmation` helper around both experiment
construction and execution. The live environment independently verifies this
confirmation before initializing its parent environment.
