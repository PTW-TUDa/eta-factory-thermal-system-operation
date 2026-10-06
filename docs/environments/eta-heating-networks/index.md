# ETA heating networks

The `eta_heating_networks` use case extends the HNHT by the Heating Network Low Temperature (HNLT).

Figure coming soon.

## MBC algorithm-mode activation

The simulation StateConfig in `experiments/mbc/state_variables.csv` forwards the
scenario signal `bsetstatusonalgorithm` to `control.bAlgorithmModeActivated` for
CHP1, CHP2, CondensingBoiler, VSI, HVFA, OuterCapillaryTubeMats, HeatExchanger1,
and HeatPump1. This follows the HNHT-only MBC pattern: activation is a separate
scenario-driven FMU input, not an agent action or an algorithm-permission override.
FMU selectors use the algorithm command only when activation and permission are
both present. Component interlocks and local physical controls remain unchanged;
selecting an ON command does not by itself guarantee physical operation.
