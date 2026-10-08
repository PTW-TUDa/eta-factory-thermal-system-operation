# MBC physical-energy accounting

## Measurement contract

Consumer and converter `env_inputs.fHeatEnergy` is a logical input, not proof that
its source is an energy counter. Simulation agent configurations explicitly
describe each selectable source in `base_config.physical_measurements`:

```json
{
  "physical_measurements": {
    "configured_observation_name": {
      "kind": "power",
      "unit": "kW",
      "positive_direction": "injection"
    }
  }
}
```

`power`/`kW` uses right-endpoint integration of measured power over actual elapsed
observation time, divided by 3600. The initialization sample is an anchor, not
an additional interval. This matches the episode evaluation's sampled-power
integration; it is not an exact reconstruction of the continuous FMU integral.

`cumulative_energy` uses counter differences. Supported units are kWh, Wh, kJ,
and J, explicitly converted to kWh. No source-name heuristic chooses the type.
For backward-compatible external/test callers without a measurement contract,
the original cumulative-kWh API remains the default. Once a contract is supplied,
an undeclared selected source fails instead of silently inheriting another type.

`injection` means positive raw measurements supply heat to the thermal market.
`withdrawal` means positive raw measurements remove heat. Physical net energy
is positive for injection and negative for withdrawal. Single-network net
measurements always overwrite both `real_energy_pos` and `real_energy_neg`,
including zero and sign changes.

## Audited simulation mappings

The StateConfig CSVs contain no separate unit column. The mappings below follow
the actual FMU/scenario sources, their scaling, the heating-network interface
contract and repository evaluation conventions. Thermal powers have scale 1.

| Setup / agent | Actual source observation | Semantics / positive direction |
| --- | --- | --- |
| Both / CHP1 | `HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate` | power, kW / injection |
| Both / CHP2 | `HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate` | power, kW / injection |
| Both / boiler | `HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate` | power, kW / injection |
| Coupled / OCTM | `HNLT_OuterCapillaryTubeMats_WMZ235_sensorState_fHeatFlowRate` | power, kW / withdrawal |
| Coupled / StaticHeating | `fHeatFlowRate_StaticHeating` | power, kW / injection; negative values withdraw |
| Coupled / CentralMachineHeating | `fHeatFlowRate_CentralMachineHeating_HNHT` | power, kW / injection; negative values withdraw |
| Coupled / CentralMachineSupply | `fHeatFlowRate_CentralMachineSupply_HNLT` | power, kW / injection |
| Coupled / Compressor | `fHeatFlowRate_Compressor` | signed power, kW / injection |
| Coupled / UnderfloorHeating | `fHeatFlowRate_UnderfloorHeating` | power, kW / injection; negative values withdraw |
| Coupled / InnerCapillaryTubeMats | `fHeatFlowRate_InnerCapillaryTubeMats` | power, kW / injection; negative values withdraw |
| HNHT-only / StaticHeating | `HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate` | power, kW / withdrawal |
| HNHT-only / CentralMachineHeating | `HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate` | power, kW / withdrawal |
| HNHT-only / HEX consumer | `HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate` | power, kW / withdrawal |
| Coupled / HP hot side | `HNHT_HNLT_HeatPump1System_WMZ342_sensorState_fHeatFlowRate` | power magnitude, kW / HNHT supply |
| Coupled / HP electricity | `HNHT_HNLT_HeatPump1System_P_el` | power magnitude, kW / electricity input |
| Coupled / HEX | `HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate` | power magnitude, kW / HNHT withdrawal and HNLT supply |

The three HNHT-only `fHeatEnergy_StaticHeating`,
`fHeatEnergy_CentralMachineHeating`, and `fHeatEnergy_HeatExchanger1` primary names
are not supplied by the simulation StateConfig. Their existing WMZ aliases are
instantaneous power. The optional primary inputs retain explicit cumulative-kWh,
positive-withdrawal compatibility contracts; they must not change the semantics
of the actual power aliases. Live configurations were inspected but not modified
or validated; this change does not qualify live operation.

VSI and HVFA retain the existing temperature-based storage-energy proxy:
`C / 3600 * delta((T_upper + T_lower) / 2)`, with C in kJ/K and temperatures in
degrees Celsius. A positive change is storage charging (negative market energy).
HNHT/HNLT system operators use the corresponding passive-buffer temperatures
and the same proxy. These are not instantaneous-power or cumulative-meter
inputs. Temperature limits, heat capacities and storage strategies are unchanged.
In particular, HVFA's configured 29,260 kJ/K versus the FMU's 25 m3 storage
remains a calibration limitation, not an accounting fix or a physics change.

## Interval completion and coupled sides

`TraderAgent.get_state` appends the boundary observation, updates the physical
ledger, and only then archives and shifts the ending slot. The same observation
anchors the next interval, whose energy starts at zero. The last completed
observation is therefore neither omitted nor counted twice. Terminal logging
continues to reconstruct on isolated copies using the same accounting path.

HP and HEX retain independent network quantities rather than a single net-energy
bucket pair. HEX integrates transferred heat once and uses it as HNHT withdrawal
and HNLT injection. HP integrates condenser heat and electrical input over the
same complete period; source heat is `max(E_heat - E_electric, 0)`. An ending
instantaneous COP is not applied retroactively to all earlier samples. COP
updates used by the existing agent remain unchanged.

The existing billing equations and network-specific cleared allocations remain
unchanged. Bids, pricing, clearing, forecast providers, action mappings, physical
interlocks, FMUs and scenario data are not modified. Accounting can nevertheless
affect a caller that explicitly controls or bids using measured-energy feedback;
physical noninterference must be verified for each run, not assumed globally.

## Forecast-study metrics

Report positive, negative, absolute and signed balancing per network. Do not use
net cancellation as evidence of good delivery. Also report component-level
balancing separately:

- HNHT demand: StaticHeatingSystem and CentralMachineHeatingSystem.
- HNLT demand/profile agents: CentralMachineSupplySystem, CompressorSystem,
  UnderfloorHeatingSystem and InnerCapillaryTubeMatsSystem.
- Structural components: OCTM, HVFA, VSI, CHP/boiler, HP and HEX.

For a forecast ablation, the primary consumer metric includes only the agents
whose information/provider is actually varied. Always retain the unchanged
consumers and structural components as separate diagnostics. Large OCTM/HVFA
imbalances caused by capacity bidding versus actual delivery are not removed by
accounting correction and must not be silently attributed to forecast errors.

See [market logging](hnht-hnlt-mbc-market-logging.md) for settlement row selection,
terminal reconstruction and the persisted market-specific fields.

## Corrected 24-hour baseline, 2026-10-08

Result series: `sim_mbc_hnht_hnlt_accounting_20261008_corrected_v1`.
Reference: `sim_mbc_hnht_hnlt_instrumented_20261008_130552_651`.
Run name: `baseline`; scenario start: 2024-11-01 00:00; seed: 123;
sampling: 180 s; duration: 86400 s. Execution used the simulation environment
only, without changing the experiment settings or FMU.

```powershell
.venv/Scripts/python.exe -B -m eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.evaluate --duration-hours 24 --scenario-start "2024-11-01 00:00" --scenario-end "2025-09-25 00:00" --series-name sim_mbc_hnht_hnlt_accounting_20261008_corrected_v1 --run-name baseline
```

For another execution, use a fresh series name; the evaluator rejects existing
artifacts. All 481 episode rows and 164 columns are identical to the reference
(maximum numeric difference 0). The evaluation JSON is identical. All logged
BUY/SELL bids, cleared quantities and clearing prices are unchanged. Each
network has 95 completed settlements plus one terminal reconstruction, covering
96 unique periods from 0 to 86400 s. The terminal period has no settlement price.

Totals exclude system-operator agents, following the existing logging semantics.
Gross balancing is the sum of component/period absolute imbalances, not the
absolute value of the net sum. All quantities below are kWh.

| Network | Positive balancing | Negative balancing | Gross balancing | Signed net |
| --- | ---: | ---: | ---: | ---: |
| HNHT | 736.266417 | -674.260464 | 1410.526881 | 62.005954 |
| HNLT | 2691.931920 | -2442.740201 | 5134.672121 | 249.191719 |

| Component | HNHT signed balancing | HNLT signed balancing |
| --- | ---: | ---: |
| OCTM | n.a. | -2262.907105 |
| HVFA | n.a. | 2387.663122 |
| VSI | -623.592323 | n.a. |
| CHP1 | 41.703926 | n.a. |
| CHP2 | 142.992051 | n.a. |
| Condensing boiler | 19.155670 | n.a. |
| HP1 | -19.789152 | -18.484663 |
| HEX1 | 501.550091 | 99.803721 |
| StaticHeating | -0.014310 | n.a. |
| CentralMachineHeating | 0 | n.a. |
| CentralMachineSupply | n.a. | 0 |
| Compressor | n.a. | 19.402210 |
| UnderfloorHeating | n.a. | 5.422900 |
| InnerCapillaryTubeMats | n.a. | 18.291534 |

| Consumer-only group | Positive | Negative | Gross | Signed net |
| --- | ---: | ---: | ---: | ---: |
| HNHT consumers | 0.081793 | -0.096103 | 0.177896 | -0.014310 |
| HNLT consumers | 43.383933 | -0.267289 | 43.651222 | 43.116644 |

Remaining structural gross balancing is 1410.348985 kWh on HNHT and
5091.020898 kWh on HNLT. OCTM still purchases 2400 kWh and physically withdraws
137.092895 kWh in the sampled-power accounting. HVFA still sells 2336.071688 kWh,
while its unchanged temperature-energy proxy indicates net charging of
51.591434 kWh. These positions explain their corrected imbalances without
changing capacity bids, prices or the ON/temperature control strategy.

HEX still withdraws HNHT heat without an HNHT cleared purchase in this asymmetric
configuration: the positive HNHT balancing of 501.550091 kWh is a structural
position, not a forecast-consumer error. HP's signed HNLT balancing of -18.484663
kWh must not hide its period-wise gross balancing of 323.925039 kWh.

All single-network physical ledgers satisfy the exclusive-sign-bucket invariant.
Their billing equations reconcile to logged balancing. Direct integration of
the saved episode agrees with their settlement energies; maximum interval
discrepancy is below 5.3e-8 kWh, due to controller float32 observations versus
the float64 episode export. Storage values remain the documented temperature
proxy, not independently calibrated physical metering.

## Validation and changed files

The source base is `88e8cba` on `feat/forecast-provider-adapter`; this correction
is an uncommitted working-tree change. No branch, parent pin, live configuration,
FMU, market model, quantity/pricing model, forecast implementation, scenario or
experiment tuning was changed. No commit or push was performed.

- New accounting regressions: 29 passed.
- Focused accounting/coupled settlement/logging/observation subset: 94 passed.
- Full repository suite: 735 passed, 0 failed, 0 skipped.
- Full Ruff check: passed; format check: all 240 Python files formatted.
- `git diff --check`: passed. Git's LF/CRLF notices are not whitespace errors.
- The full suite has one existing third-party Pydantic deprecation warning.

Modified tracked files:

```text
eta_factory_thermal_system_operation/utils/mbc_utils/components/trader.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/consumer.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/converter.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/storage.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/system_operator.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/heat_pump.py
eta_factory_thermal_system_operation/utils/mbc_utils/components/heat_exchanger.py
eta_factory_thermal_system_operation/eta_heating_networks/controller/eta_heating_networks_mbc_agents.json
eta_factory_thermal_system_operation/eta_hnht_only/controller/eta_hnht_only_mbc_agents.json
```

New source/documentation files:

```text
eta_factory_thermal_system_operation/tests/test_physical_energy_settlement.py
docs/environments/mbc-physical-energy-accounting.md
```

The baseline artifacts are generated, ignored results, not staged source files.
Readiness applies to simulated forecast ablations under the existing physical
model and component strategies, not to live operation or storage calibration.
