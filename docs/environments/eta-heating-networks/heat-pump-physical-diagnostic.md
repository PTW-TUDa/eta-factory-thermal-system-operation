# HeatPump1 physical activation diagnostic

## Scope and evidence

Diagnosed on `feat/forecast-provider-adapter`, based on `89b5863`, with a
15-minute simulation (`live=False`), 180-second sampling, and the unchanged MBC
scenario/configuration. The only experiment overrides were the episode duration
and result naming. No controller, action, setpoint, FMU, permission, or interlock
was modified. The additional StateConfig rows are external outputs only; the
16 actions, 28 agent observations, and 40 external inputs remain unchanged.

Local artifacts are under
`eta_heating_networks/results/hp-physical-blocker-diagnostic/`, including
`smoke-15min_000-01_episode.csv` and `runtime_probe.json`. The latter contains
additional type-correct FMI reads. Generated results are not versioned.

## Demonstrated blocking condition

Within `HNHT_HNLT.HeatPump1System.HeatPump`, the physical ON status is an alias
of `compressionChiller_Physical.greaterEqualThreshold.y` (VR `1711288525`).
The comparison input is `compressionChiller_Physical.fOperatingPoint`
(VR `33554530`) and its threshold is `0.01` (VR `100674094`).

The first false Boolean in the traced chain is therefore:

```text
fOperatingPoint >= 0.01
approximately 0 >= 0.01 -> false
```

The upstream zero originates before the physical model: the local controller's
selected output `controlChiller.switch.u1` is `0`, even though its ON input is
`1`. Its output `controlChiller.fSetPointInternal` is also `0` (VR `1174420113`),
which aliases the physical `fSetPoint` and `firstOrder.u`. The first-order output
aliases `fOperatingPoint`; its time constant is 120 seconds. Tiny negative
values around `1e-20` are numerical residuals, not meaningful activation.

The temperature-conditioned output has a different VR (`1174420110`), and is
not the input of the ON-status comparator. The temperature check does not
reject a nonzero request in this run: its input and output are both effectively
zero, and all measured temperatures are within the exported limits.

## Per-step evidence

All temperatures in this table are Kelvin. `u` is the normalized physical
operating point; both mass flows are positive into the physical component.

| Time (s) | Selected ON | Controller ON | Mode | Setpoint | Controller output | u | T1 | T2 | Source kg/s | Sink kg/s | Temperature checks | Physical ON |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 180 | 1 | 1 | 1 | 338.150 | 0 | 0 | 312.740 | 319.586 | 0.5902 | 0.7813 | pass | 0 |
| 360 | 1 | 1 | 1 | 338.150 | 0 | 0 | 312.172 | 321.170 | 0.5902 | 0.7813 | pass | 0 |
| 540 | 1 | 1 | 1 | 338.150 | 0 | approximately 0 | 311.933 | 321.968 | 0.5902 | 0.7813 | pass | 0 |
| 720 | 1 | 1 | 1 | 338.150 | 0 | approximately 0 | 311.665 | 322.372 | 0.5902 | 0.7813 | pass | 0 |
| 900 | 1 | 1 | 1 | 338.150 | 0 | approximately 0 | 311.377 | 322.445 | 0.5902 | 0.7813 | pass | 0 |

T1 (cool/source inlet) limits: `[273.15, 313.15] K`.
T2 (heat/sink inlet) limits: `[273.15, 353.15] K`.
The exported `conditionCheck` has only these four limits, T1/T2, a Real input,
and a Real output: no direct Boolean inputs or flow condition are exported.
No anti-cycling condition has been identified in this exposed status path.
The physical-level `fSetPointInternal` variable does not exist; the available
internal result is `conditionCheck.fSetPointInternal`.

## Local control and automatic-path comparison

The local temperature feedback signals alias `fromKelvin1.Celsius` and
`fromKelvin.Celsius`, but the controller receives the numeric setpoint
`338.15`. At 180 seconds:

- Chiller feedback: `37.1645 degC`; error: `37.1645 - 338.15 = -300.9855`;
  proportional-controller output: `0`.
- Heat-pump feedback: `44.7579 degC`; error: `338.15 - 44.7579 = 293.3921`;
  proportional-controller output: `1`.
- Selected pre-ON-switch output: `0`; controller ON: `1`; physical request: `0`.

The selected output equals the Chiller output, not the HeatPump output, in all
five steps. Equality alone does not prove the internal mode-dispatch formula:
the source of `ThermalSystemsControlLib` is not available locally and the FMU
does not contain exported C/Modelica source. Do not assume a replacement mode
number without verifying that library's contract with the FMU author.

The automatic path uses the same top-level setpoint: `65 + 273.15` in
`ThermalNetworks/HNHT_HNLT.mo`. The nested automatic control mode is also `1`,
set by `integerExpression7` in `Systems/HNHT_HNLT/HeatPump1System.mo`.
Nested pump/valve commands are supplied by the same `systemFlowControl`
sequence. Thus the suspicious temperature/mode combination is not unique to
the MBC adapter. No automatic comparison run was required for this static
interface comparison; physical automatic operation is not asserted.

## Classification and next boundary

Confirmed classification: **E, FMU-local control condition**. The exact status
comparison fails because the local controller requests zero operating point.
Missing hydraulic flow (B) and temperature-envelope rejection (C) do not
explain the sampled states. No evidence identifies an anti-cycling lock (D).

The Celsius/Kelvin discrepancy and mode-dependent output selection warrant
investigation as **F, a possible model/interface issue**. A semantically invalid
MBC command (A) cannot be assigned uniquely because the automatic path provides
the same setpoint/mode combination. Ask the FMU author to confirm:

1. The units expected by `controlChiller.fSetPoint`.
2. The exact mapping of `nControlMode` to direct, Chiller, and HeatPump control.
3. Whether the automatic `338.15`/mode-1 combination is intended.

A Python-side adapter fix is appropriate only after that contract is confirmed;
a correction inside the compiled local controller requires the FMU author and
a separately validated export. Do not lower the status threshold, override
physical status, or bypass temperature conditions.

After an approved behavioral fix, first repeat this short command-chain check,
then run a newly named six-hour baseline with unchanged scenario, seed, and
initial conditions. The present diagnostic-only change does not justify
repeating a baseline by itself. Preserve earlier results; algorithm activation
and any later physical-control correction are different behavioral milestones.
